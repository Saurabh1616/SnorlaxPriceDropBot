"""Database repositories for users, products, price history, tracking, and pending force-sub requests."""

from __future__ import annotations

import json
import secrets
from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bot.database.models import (
    AlertMode,
    PendingRequest,
    PriceHistory,
    Product,
    TrackedItem,
    User,
    utcnow,
)


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def upsert(
        self,
        user_id: int,
        username: str | None = None,
        first_name: str | None = None,
    ) -> User:
        user = await self.get(user_id)
        if user is None:
            user = User(id=user_id, username=username, first_name=first_name)
            self.session.add(user)
            await self.session.flush()
            return user
        if username is not None:
            user.username = username
        if first_name is not None:
            user.first_name = first_name
        user.updated_at = utcnow()
        return user

    async def count_all(self) -> int:
        res = await self.session.execute(select(func.count(User.id)))
        return int(res.scalar_one() or 0)

    async def list_digest_users(self, frequency: str) -> Sequence[User]:
        res = await self.session.execute(
            select(User).where(User.digest_frequency == frequency, User.is_banned.is_(False))
        )
        return res.scalars().all()

    async def list_all_ids(self) -> Sequence[int]:
        res = await self.session.execute(select(User.id).where(User.is_banned.is_(False)))
        return res.scalars().all()


class ProductRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, product_id: int) -> Product | None:
        return await self.session.get(Product, product_id)

    async def get_by_key(self, platform: str, external_id: str, variant_key: str = "default") -> Product | None:
        res = await self.session.execute(
            select(Product).where(
                Product.platform == platform,
                Product.external_id == external_id,
                Product.variant_key == variant_key,
            )
        )
        return res.scalar_one_or_none()

    async def upsert_snapshot(
        self,
        *,
        platform: str,
        external_id: str,
        variant_key: str,
        title: str,
        url: str,
        current_price: float,
        mrp: float | None = None,
        image_url: str | None = None,
        in_stock: bool = True,
        rating: float | None = None,
        review_count: int | None = None,
        variants: list[dict] | None = None,
        check_interval_minutes: int = 60,
        record_history_min_gap_minutes: int = 15,
    ) -> tuple[Product, float | None]:
        """Insert or update product and append a price history point if enough time/change elapsed.

        Returns (product, previous_price_or_None).
        """
        now = utcnow()
        product = await self.get_by_key(platform, external_id, variant_key)
        variants_json = json.dumps(variants) if variants is not None else None
        prev_price: float | None = None

        if product is None:
            product = Product(
                platform=platform,
                external_id=external_id,
                variant_key=variant_key,
                title=title[:500],
                url=url,
                image_url=image_url,
                current_price=current_price,
                mrp=mrp,
                in_stock=in_stock,
                rating=rating,
                review_count=review_count,
                lowest_ever_price=current_price,
                lowest_ever_at=now,
                highest_ever_price=current_price,
                available_variants_json=variants_json,
                last_checked_at=now,
                next_check_at=now + timedelta(minutes=check_interval_minutes),
                check_interval_minutes=check_interval_minutes,
                consecutive_failures=0,
            )
            self.session.add(product)
            await self.session.flush()
            self.session.add(
                PriceHistory(product_id=product.id, price=current_price, mrp=mrp, in_stock=in_stock, recorded_at=now)
            )
            await self.session.flush()
            return product, None

        prev_price = product.current_price
        product.title = title[:500] or product.title
        product.url = url or product.url
        if image_url:
            product.image_url = image_url
        product.current_price = current_price
        if mrp is not None:
            product.mrp = mrp
        product.in_stock = in_stock
        if rating is not None:
            product.rating = rating
        if review_count is not None:
            product.review_count = review_count
        if variants_json is not None:
            product.available_variants_json = variants_json
        if current_price < product.lowest_ever_price:
            product.lowest_ever_price = current_price
            product.lowest_ever_at = now
        if current_price > product.highest_ever_price:
            product.highest_ever_price = current_price
        product.last_checked_at = now
        product.next_check_at = now + timedelta(minutes=product.check_interval_minutes)
        product.consecutive_failures = 0

        # Avoid duplicate history spam on rapid clicks unless price changed
        latest_res = await self.session.execute(
            select(PriceHistory)
            .where(PriceHistory.product_id == product.id)
            .order_by(PriceHistory.recorded_at.desc())
            .limit(1)
        )
        latest = latest_res.scalar_one_or_none()
        should_append = (
            latest is None
            or abs(latest.price - current_price) > 0.01
            or (now - latest.recorded_at) >= timedelta(minutes=record_history_min_gap_minutes)
        )
        if should_append:
            self.session.add(
                PriceHistory(product_id=product.id, price=current_price, mrp=mrp, in_stock=in_stock, recorded_at=now)
            )
        await self.session.flush()
        return product, prev_price

    async def get_history(self, product_id: int, days: int = 30) -> Sequence[PriceHistory]:
        cutoff = utcnow() - timedelta(days=days)
        res = await self.session.execute(
            select(PriceHistory)
            .where(PriceHistory.product_id == product_id, PriceHistory.recorded_at >= cutoff)
            .order_by(PriceHistory.recorded_at.asc())
        )
        return res.scalars().all()

    async def list_due_for_check(self, limit: int = 25) -> Sequence[Product]:
        now = utcnow()
        # Only check products that have at least one active tracked_item
        subq = select(TrackedItem.product_id).where(TrackedItem.is_active.is_(True)).distinct()
        res = await self.session.execute(
            select(Product)
            .where(Product.id.in_(subq), Product.next_check_at <= now)
            .order_by(Product.next_check_at.asc())
            .limit(limit)
        )
        return res.scalars().all()

    async def mark_failure(self, product_id: int, backoff_minutes: int = 60) -> None:
        product = await self.get(product_id)
        if product is None:
            return
        product.consecutive_failures += 1
        delay = min(backoff_minutes * max(1, product.consecutive_failures), 360)
        product.next_check_at = utcnow() + timedelta(minutes=delay)

    async def count_all(self) -> int:
        res = await self.session.execute(select(func.count(Product.id)))
        return int(res.scalar_one() or 0)


class TrackedItemRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, item_id: int) -> TrackedItem | None:
        res = await self.session.execute(
            select(TrackedItem).options(selectinload(TrackedItem.product)).where(TrackedItem.id == item_id)
        )
        return res.scalar_one_or_none()

    async def get_by_chat_product(self, chat_id: int, product_id: int) -> TrackedItem | None:
        res = await self.session.execute(
            select(TrackedItem)
            .options(selectinload(TrackedItem.product))
            .where(TrackedItem.chat_id == chat_id, TrackedItem.product_id == product_id)
        )
        return res.scalar_one_or_none()

    async def upsert_track(
        self,
        *,
        chat_id: int,
        user_id: int,
        product: Product,
        alert_mode: str = AlertMode.ANY_DROP.value,
        target_price: float | None = None,
        target_drop_percent: float | None = None,
        priority: str = "normal",
    ) -> TrackedItem:
        item = await self.get_by_chat_product(chat_id, product.id)
        if item is None:
            item = TrackedItem(
                chat_id=chat_id,
                user_id=user_id,
                product_id=product.id,
                alert_mode=alert_mode,
                target_price=target_price,
                target_drop_percent=target_drop_percent,
                baseline_price=product.current_price,
                is_active=True,
                priority=priority,
            )
            self.session.add(item)
            await self.session.flush()
        else:
            item.alert_mode = alert_mode
            item.target_price = target_price
            item.target_drop_percent = target_drop_percent
            item.baseline_price = product.current_price
            item.is_active = True
            item.priority = priority
            item.updated_at = utcnow()

        if priority == "high" and product.check_interval_minutes > 30:
            product.check_interval_minutes = 30
        await self.session.flush()
        item.product = product
        return item

    async def list_for_chat(self, chat_id: int, active_only: bool = False) -> Sequence[TrackedItem]:
        stmt = (
            select(TrackedItem)
            .options(selectinload(TrackedItem.product))
            .where(TrackedItem.chat_id == chat_id)
            .order_by(TrackedItem.created_at.desc())
        )
        if active_only:
            stmt = stmt.where(TrackedItem.is_active.is_(True))
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def list_active_for_product(self, product_id: int) -> Sequence[TrackedItem]:
        res = await self.session.execute(
            select(TrackedItem)
            .options(selectinload(TrackedItem.product))
            .where(TrackedItem.product_id == product_id, TrackedItem.is_active.is_(True))
        )
        return res.scalars().all()

    async def delete_item(self, item_id: int, chat_id: int) -> bool:
        res = await self.session.execute(
            delete(TrackedItem).where(TrackedItem.id == item_id, TrackedItem.chat_id == chat_id)
        )
        return (res.rowcount or 0) > 0

    async def count_active(self) -> int:
        res = await self.session.execute(
            select(func.count(TrackedItem.id)).where(TrackedItem.is_active.is_(True))
        )
        return int(res.scalar_one() or 0)


class PendingRequestRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, user_id: int, chat_id: int, action_type: str, payload: dict) -> str:
        token = secrets.token_urlsafe(9)[:12]
        req = PendingRequest(
            token=token,
            user_id=user_id,
            chat_id=chat_id,
            action_type=action_type,
            payload_json=json.dumps(payload),
        )
        self.session.add(req)
        await self.session.flush()
        return token

    async def pop(self, token: str, user_id: int) -> PendingRequest | None:
        req = await self.session.get(PendingRequest, token)
        if req is None or req.user_id != user_id:
            return None
        await self.session.delete(req)
        await self.session.flush()
        return req

    async def purge_expired(self, hours: int = 24) -> int:
        cutoff = utcnow() - timedelta(hours=hours)
        res = await self.session.execute(
            delete(PendingRequest).where(PendingRequest.created_at < cutoff)
        )
        return int(res.rowcount or 0)
