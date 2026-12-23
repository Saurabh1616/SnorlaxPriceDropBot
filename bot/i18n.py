"""Internationalization (English + Hindi) message catalog."""

from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "welcome": (
            "👋 <b>Welcome to {bot_name}!</b>\n\n"
            "Track prices across <b>Amazon.in, Flipkart, Meesho, Myntra, Ajio, Nykaa, Tata Cliq, Snapdeal</b> and more.\n\n"
            "📌 <b>How to use:</b>\n"
            "• Paste any <b>product link</b> (or app share text + link) for instant price analysis\n"
            "• Or send <code>search iPhone 16 128GB</code> (or just type a product name)\n"
            "• Set <b>Target Price</b> or <b>% Drop</b> alerts &amp; get real-time notifications\n\n"
            "Use the buttons below or /help to explore all commands."
        ),
        "help": (
            "📖 <b>Snorlax Price Tracker — Help</b>\n\n"
            "<b>Commands:</b>\n"
            "• /start — Main menu &amp; quick guide\n"
            "• /check &lt;url or query&gt; — Analyze a product link or search\n"
            "• /compare &lt;product&gt; — Compare prices across Indian stores\n"
            "• /myproducts — Manage tracked products &amp; alerts\n"
            "• /refresh — Refresh all your tracked products\n"
            "• /settings — Language (EN/HI), Digest, Affiliate links\n"
            "• /export — Export your watchlist as CSV\n"
            "• /pause &lt;id&gt; | /resume &lt;id&gt; | /stop &lt;id&gt; — Control tracking\n"
            "• /about — Bot details, privacy &amp; supported stores\n"
            "• /ping — Check bot latency &amp; uptime\n"
            "• /help — Show this message\n\n"
            "<b>Supported Sites:</b>\n"
            "Amazon.in, Flipkart, Meesho, Myntra, Ajio, Nykaa, Tata Cliq, Snapdeal + other Indian stores.\n\n"
            "💡 <i>Tip: Add me to a Telegram group so admins can track deals for the whole group!</i>"
        ),
        "about": (
            "ℹ️ <b>{bot_name}</b> (<code>v{version}</code>)\n\n"
            "An automated Indian e-commerce price tracker &amp; smart buying advisor.\n\n"
            "• <b>Stores:</b> Amazon.in, Flipkart, Meesho, Myntra, Ajio, Nykaa, Tata Cliq, Snapdeal + Schema.org fallback\n"
            "• <b>Analytics:</b> 30-day low/high/avg, Deal Score (0–10), Buy/Wait verdict, 5-day drop probability &amp; Indian sale calendar\n"
            "• <b>Extras:</b> Matplotlib PNG charts, Deal Cards, Audio Summaries (EN/HI), CSV export &amp; Group watchlists\n"
            "• <b>Channel:</b> {channel}\n\n"
            "🔐 We store only your Telegram ID, preferences, and tracked product links. No personal payment or login data is ever collected."
        ),
        "forcesub_prompt": (
            "🚫 <b>Access Restricted!</b>\n\n"
            "Please join <b>{channel}</b> to unlock unlimited price tracking &amp; deal alerts.\n\n"
            "After joining, tap <b>🔄 Try Again</b> below — your request is saved automatically!"
        ),
        "forcesub_still_not_joined": "❌ You haven't joined {channel} yet! Please join first, then tap Try Again.",
        "forcesub_verified": "✅ Membership verified! Running your saved request now...",
        "analyzing": "🔎 Fetching live price &amp; building smart analysis...",
        "searching": "🔍 Searching Indian stores for <b>{query}</b>...",
        "rate_limited": "⏳ You're sending requests too fast. Please wait a few seconds and try again.",
        "blocked_or_unavailable": (
            "⚠️ Could not fetch live price right now (the store may be blocking automated requests or the product is unavailable).\n\n"
            "💡 Try again in a moment, send a direct product URL, or use <code>search &lt;product name&gt;</code>."
        ),
        "no_results": "😕 No products found for <b>{query}</b>. Try a more specific product name or paste a direct link.",
        "empty_watchlist": (
            "📭 Your watchlist is empty!\n\n"
            "Send any Amazon, Flipkart, Meesho, Myntra, Ajio, Nykaa, Tata Cliq, or Snapdeal link (or search query) to start tracking."
        ),
        "watchlist_header": "📋 <b>Tracked Products ({count})</b>\n",
        "watchlist_footer": "\nTap a product to inspect, ⏸/▶️ to pause/resume, or 🗑 to remove.",
        "settings_title": (
            "⚙️ <b>Your Settings</b>\n\n"
            "🌐 Language: <b>{language}</b>\n"
            "📬 Summary Digest: <b>{digest}</b>\n"
            "🏷 Affiliate Tag on Buy Links: <b>{affiliate}</b>"
        ),
        "menu_watchlist": "📋 My Watchlist",
        "menu_settings": "⚙️ Settings",
        "menu_help": "📖 Help & Sites",
        "menu_about": "ℹ️ About",
        "menu_ping": "🏓 Check Ping",
        "menu_back": "⬅️ Main Menu",
        "btn_join": "📢 Join Channel",
        "btn_try_again": "🔄 Try Again",
        "btn_track": "📌 Track Price",
        "btn_tracking_active": "✅ Tracking (Pause)",
        "btn_tracking_paused": "⏸ Paused (Resume)",
        "btn_target_alert": "🎯 Set Target Alert",
        "btn_pct_alert": "📉 Set % Drop Alert",
        "btn_refresh": "🔄 Refresh",
        "btn_chart": "📊 View Chart",
        "btn_compare": "🔍 Compare Sites",
        "btn_variants": "🎨 Variants",
        "btn_buy_now": "🛒 Buy Now",
        "btn_deal_card": "🪪 Deal Card",
        "btn_voice_summary": "🎙 Audio Summary",
        "btn_stop": "🗑 Stop Tracking",
        "btn_refresh_all": "🔄 Refresh All",
        "btn_export_csv": "📤 Export CSV",
        "btn_back": "⬅️ Back",
        "btn_custom_target": "✍️ Enter Custom ₹ Price",
        "buy_now": "Buy now",
        "wait_days": "Wait a few days",
        "slight_wait": "Neutral / Watch closely",
    },
    "hi": {
        "welcome": (
            "👋 <b>{bot_name} में आपका स्वागत है!</b>\n\n"
            "<b>Amazon.in, Flipkart, Meesho, Myntra, Ajio, Nykaa, Tata Cliq, Snapdeal</b> और अन्य स्टोर्स पर कीमतें ट्रैक करें।\n\n"
            "📌 <b>कैसे इस्तेमाल करें:</b>\n"
            "• तुरंत विश्लेषण के लिए कोई भी <b>प्रोडक्ट लिंक</b> (या शेयर टेक्स्ट + लिंक) भेजें\n"
            "• या लिखें <code>search iPhone 16 128GB</code> (या सीधे प्रोडक्ट का नाम)\n"
            "• <b>टारगेट प्राइस</b> या <b>% गिरावट</b> अलर्ट सेट करें\n\n"
            "नीचे दिए बटन या /help का उपयोग करें।"
        ),
        "help": (
            "📖 <b>Snorlax Price Tracker — सहायता</b>\n\n"
            "<b>कमांड्स:</b>\n"
            "• /start — मुख्य मेनू और गाइड\n"
            "• /check &lt;लिंक या नाम&gt; — कीमत जांचें\n"
            "• /compare &lt;प्रोडक्ट&gt; — सभी स्टोर्स पर कीमत तुलना\n"
            "• /myproducts — ट्रैक किए गए प्रोडक्ट देखें\n"
            "• /refresh — सभी प्रोडक्ट की कीमत अपडेट करें\n"
            "• /settings — भाषा (EN/HI), डाइजेस्ट, एफिलिएट\n"
            "• /export — वॉचलिस्ट CSV डाउनलोड करें\n"
            "• /pause &lt;id&gt; | /resume &lt;id&gt; | /stop &lt;id&gt; — ट्रैकिंग कंट्रोल\n"
            "• /about — बॉट की जानकारी और सपोर्टेड साइट्स\n"
            "• /ping — बॉट की स्पीड (लैटेंसी) और अपटाइम जांचें"
        ),
        "about": (
            "ℹ️ <b>{bot_name}</b> (<code>v{version}</code>)\n\n"
            "भारतीय ई-कॉमर्स स्टोर्स के लिए स्मार्ट प्राइस ट्रैकर और शॉपिंग सलाहकार।\n\n"
            "• <b>स्टोर्स:</b> Amazon.in, Flipkart, Meesho, Myntra, Ajio, Nykaa, Tata Cliq, Snapdeal\n"
            "• <b>स्मार्ट फीचर्स:</b> 30-दिन का लो/हाई/औसत, डील स्कोर (0–10), खरीदें या रुकें सलाह, और सेल कैलेंडर\n"
            "• <b>अन्य फीचर्स:</b> PNG प्राइस चार्ट, डील कार्ड, ऑडियो सारांश, CSV एक्सपोर्ट और ग्रुप वॉचलिस्ट\n"
            "• <b>चैनल:</b> {channel}"
        ),
        "forcesub_prompt": (
            "🚫 <b>एक्सेस प्रतिबंधित!</b>\n\n"
            "बॉट इस्तेमाल करने के लिए कृपया <b>{channel}</b> चैनल जॉइन करें।\n\n"
            "जॉइन करने के बाद नीचे <b>🔄 Try Again</b> दबाएं — आपका लिंक अपने आप प्रोसेस हो जाएगा!"
        ),
        "forcesub_still_not_joined": "❌ आपने अभी तक {channel} जॉइन नहीं किया है! पहले जॉइन करें फिर Try Again दबाएं।",
        "forcesub_verified": "✅ सदस्यता सत्यापित! आपका अनुरोध प्रोसेस हो रहा है...",
        "analyzing": "🔎 लाइव कीमत और स्मार्ट विश्लेषण तैयार किया जा रहा है...",
        "searching": "🔍 भारतीय स्टोर्स पर <b>{query}</b> खोजा जा रहा है...",
        "rate_limited": "⏳ आप बहुत तेज़ी से अनुरोध भेज रहे हैं। कृपया कुछ सेकंड प्रतीक्षा करें।",
        "blocked_or_unavailable": (
            "⚠️ अभी लाइव कीमत नहीं मिल सकी (स्टोर ने अस्थायी रूप से ब्लॉक किया हो सकता है या प्रोडक्ट उपलब्ध नहीं है)।\n\n"
            "💡 कुछ देर बाद पुनः प्रयास करें या सीधे प्रोडक्ट का नाम सर्च करें।"
        ),
        "no_results": "😕 <b>{query}</b> के लिए कोई प्रोडक्ट नहीं मिला। कृपया स्पष्ट नाम या सीधा लिंक भेजें।",
        "empty_watchlist": "📭 आपकी वॉचलिस्ट खाली है!\n\nट्रैकिंग शुरू करने के लिए कोई भी प्रोडक्ट लिंक या नाम भेजें।",
        "watchlist_header": "📋 <b>ट्रैक किए गए प्रोडक्ट ({count})</b>\n",
        "watchlist_footer": "\nप्रोडक्ट देखने के लिए नाम पर टैप करें, ⏸/▶️ से रोकें/चलाएं, या 🗑 से हटाएं।",
        "settings_title": (
            "⚙️ <b>आपकी सेटिंग्स</b>\n\n"
            "🌐 भाषा: <b>{language}</b>\n"
            "📬 सारांश रिपोर्ट: <b>{digest}</b>\n"
            "🏷 Buy लिंक पर एफिलिएट टैग: <b>{affiliate}</b>"
        ),
        "menu_watchlist": "📋 मेरी वॉचलिस्ट",
        "menu_settings": "⚙️ सेटिंग्स",
        "menu_help": "📖 सहायता",
        "menu_about": "ℹ️ जानकारी",
        "menu_ping": "🏓 पिंग जांचें",
        "menu_back": "⬅️ मुख्य मेनू",
        "btn_join": "📢 चैनल जॉइन करें",
        "btn_try_again": "🔄 Try Again",
        "btn_track": "📌 ट्रैक करें",
        "btn_tracking_active": "✅ ट्रैक चालू (रोकें)",
        "btn_tracking_paused": "⏸ रुका हुआ (चलाएं)",
        "btn_target_alert": "🎯 टारगेट कीमत",
        "btn_pct_alert": "📉 % गिरावट अलर्ट",
        "btn_refresh": "🔄 रिफ्रेश",
        "btn_chart": "📊 चार्ट देखें",
        "btn_compare": "🔍 साइट तुलना",
        "btn_variants": "🎨 वेरिएंट",
        "btn_buy_now": "🛒 अभी खरीदें",
        "btn_deal_card": "🪪 डील कार्ड",
        "btn_voice_summary": "🎙 ऑडियो सारांश",
        "btn_stop": "🗑 हटाएं",
        "btn_refresh_all": "🔄 सभी रिफ्रेश",
        "btn_export_csv": "📤 CSV एक्सपोर्ट",
        "btn_back": "⬅️ वापस",
        "btn_custom_target": "✍️ कस्टम ₹ कीमत लिखें",
        "buy_now": "अभी खरीदें",
        "wait_days": "कुछ दिन प्रतीक्षा करें",
        "slight_wait": "सामान्य / नज़र रखें",
    },
}


def t(lang: str, key: str, **kwargs: object) -> str:
    locale = STRINGS.get(lang if lang in STRINGS else "en", STRINGS["en"])
    template = locale.get(key, STRINGS["en"].get(key, key))
    return template.format(**kwargs) if kwargs else template
