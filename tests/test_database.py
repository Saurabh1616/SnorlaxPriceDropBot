"""Tests for database repositories (products, price history, tracked watchlist)."""

from __future__ import annotations

import pytest

from bot.database.models import AlertMode
from bot.database.repositories import ProductRepository, TrackedItemRepository, UserRepository


@pytest.mark.asyncio
async def test_product_snapshot_and_watchlist_crud(db):
    async with db.session() as session:
        user = await UserRepository(session).upsert(101, "saurabh", "Saurabh")
        assert user.id == 101

        prod_repo = ProductRepository(session)
        p1, prev = await prod_repo.upsert_snapshot(
            platform="amazon",
            external_id="B001",
            variant_key="default",
            title="Test Mechanical Keyboard",
            url="https://www.amazon.in/dp/B001",
            current_price=3499.0,
            mrp=4999.0,
        )
        assert prev is None
        assert p1.lowest_ever_price == 3499.0

        # Price drops
        p2, prev2 = await prod_repo.upsert_snapshot(
            platform="amazon",
            external_id="B001",
            variant_key="default",
            title="Test Mechanical Keyboard",
            url="https://www.amazon.in/dp/B001",
            current_price=2999.0,
        )
        assert prev2 == 3499.0
        assert p2.lowest_ever_price == 2999.0

        hist = await prod_repo.get_history(p2.id, days=30)
        assert len(hist) == 2

        track_repo = TrackedItemRepository(session)
        item = await track_repo.upsert_track(
            chat_id=101,
            user_id=101,
            product=p2,
            alert_mode=AlertMode.TARGET_PRICE.value,
            target_price=2500.0,
            priority="high",
        )
        assert item.is_active is True
        items = await track_repo.list_for_chat(101)
        assert len(items) == 1

        deleted = await track_repo.delete_item(item.id, 101)
        assert deleted is True
