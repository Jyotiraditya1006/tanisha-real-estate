/* Tanisha Real Estate — Public Site Interactive Controller */
(function () {
  "use strict";

  const bootEl = document.getElementById("bootData");
  const BOOT = bootEl ? JSON.parse(bootEl.textContent || "{}") : {};
  const PHONE_RAW = String(BOOT.phoneRaw || "919320665999").replace(/\D/g, "");
  const OFFICE_ADDR = BOOT.officeAddress || "Shop No. 34, Shah Arcade, Sector 6, Kharghar, Navi Mumbai — 410210";
  const PHONE_PRIMARY = BOOT.phonePrimary || "+91 93206 65999";
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function waUrl(msg) {
    return "https://wa.me/" + PHONE_RAW + "?text=" + encodeURIComponent(msg);
  }

  function formatINRShort(num) {
    if (num >= 10000000) return "₹" + (num / 10000000).toFixed(2) + " Cr";
    if (num >= 100000) return "₹" + (num / 100000).toFixed(2) + " Lakh";
    return "₹" + Math.round(num).toLocaleString("en-IN");
  }

  function toast(msg, type) {
    const wrap = document.getElementById("toastWrap");
    if (!wrap) return;
    const el = document.createElement("div");
    el.className = "toast " + (type || "");
    el.textContent = msg;
    wrap.appendChild(el);
    setTimeout(() => el.remove(), 4000);
  }

  /* ---------------- NAV & MOBILE MENU ---------------- */
  const nav = document.getElementById("nav");
  function onNav() {
    if (nav) nav.classList.toggle("scrolled", window.scrollY > 40);
  }
  window.addEventListener("scroll", onNav, { passive: true });
  onNav();

  const mobileMenu = document.getElementById("mobileMenu");
  const navBurger = document.getElementById("navBurger");
  const mobileClose = document.getElementById("mobileMenuClose");
  if (navBurger && mobileMenu) {
    navBurger.addEventListener("click", () => { mobileMenu.hidden = false; document.body.style.overflow = "hidden"; });
    const closeMenu = () => { mobileMenu.hidden = true; document.body.style.overflow = ""; };
    if (mobileClose) mobileClose.addEventListener("click", closeMenu);
    mobileMenu.querySelectorAll("a").forEach((a) => a.addEventListener("click", closeMenu));
  }

  /* ---------------- HERO PARALLAX & SCROLL FLYTHROUGH ---------------- */
  const heroBg = document.getElementById("heroBg");
  const fly = document.getElementById("fly");
  const flyImg = document.getElementById("flyImg");
  const flyFade = document.getElementById("flyFade");
  const flyStep = document.getElementById("flyStep");
  const flyTitle = document.getElementById("flyTitle");
  const flyText = document.getElementById("flyText");

  const stages = [
    {
      step: "01 — The Approach",
      title: "Rise above<br>Kharghar.",
      text: "Keep scrolling. We fly you up the facade — the same way we walk every client through a building, floor by floor, view by view."
    },
    {
      step: "02 — The Climb",
      title: "Every floor,<br>a different life.",
      text: "Garden calm below, hill views in the middle, sky residences above. The right floor depends on the life you want to live in it."
    },
    {
      step: "03 — Arrive Home",
      title: "Now choose<br>your floor.",
      text: "Tap a level on the facade below to inspect the tier and instantly filter live verified homes in Kharghar."
    }
  ];

  let curStage = -1;
  let ticking = false;
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }

  function updateScroll() {
    ticking = false;
    const y = window.scrollY;
    const vh = window.innerHeight;
    if (heroBg && !reduced && y < vh * 1.2) {
      heroBg.style.transform = "translateY(" + (y * 0.22) + "px) scale(1.04)";
    }
    if (!fly || !flyImg) return;
    const r = fly.getBoundingClientRect();
    const total = fly.offsetHeight - vh;
    const p = total > 0 ? clamp(-r.top / total, 0, 1) : 0;
    if (r.bottom > 0 && r.top < vh) {
      if (!reduced) {
        const scale = 1.55 - p * 0.5;
        const ty = 14 - p * 26;
        flyImg.style.transform = "scale(" + scale + ") translateY(" + ty + "%)";
      }
      const idx = p < 0.36 ? 0 : (p < 0.72 ? 1 : 2);
      if (idx !== curStage) {
        curStage = idx;
        flyFade.classList.add("swap");
        setTimeout(() => {
          flyStep.textContent = stages[idx].step;
          flyTitle.innerHTML = stages[idx].title;
          flyText.textContent = stages[idx].text;
          flyFade.classList.remove("swap");
        }, reduced ? 0 : 220);
        for (let i = 0; i < 3; i++) {
          const rail = document.getElementById("rail" + i);
          if (rail) rail.classList.toggle("on", i <= idx);
        }
      }
    }
  }
  window.addEventListener("scroll", () => {
    if (!ticking) { ticking = true; requestAnimationFrame(updateScroll); }
  }, { passive: true });
  window.addEventListener("resize", updateScroll);
  updateScroll();

  /* ---------------- REVEAL ---------------- */
  const io = ("IntersectionObserver" in window)
    ? new IntersectionObserver((entries) => {
        entries.forEach((e) => {
          if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
        });
      }, { threshold: 0.1 })
    : null;
  document.querySelectorAll(".reveal").forEach((el) => io ? io.observe(el) : el.classList.add("in"));

  /* ---------------- FLOOR EXPLORER ---------------- */
  const FLOORS = {};
  (BOOT.floorTiers || []).forEach((t) => {
    FLOORS[t.key] = {
      key: t.key,
      label: t.label,
      range: t.range_label,
      title: t.title,
      desc: t.description,
      specs: t.specs || [],
      img: t.image_url,
      alt: t.image_alt,
      msg: t.wa_message,
      repLevel: t.rep_level,
      availableCount: t.available_count || 0
    };
  });

  const REP_LEVEL = { garden: 4, hill: 12, sky: 21, penthouse: 27 };
  function floorForLevel(l) {
    return l >= 25 ? "penthouse" : l >= 17 ? "sky" : l >= 8 ? "hill" : "garden";
  }
  function levelTop(l) {
    return 82 - (l - 2) * (62 / 26);
  }

  let currentFloor = "hill";
  let currentLevel = 12;

  const tabsEl = document.getElementById("floorTabs");
  if (tabsEl && Object.keys(FLOORS).length) {
    Object.keys(FLOORS).forEach((key) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = FLOORS[key].label;
      b.dataset.floor = key;
      b.setAttribute("role", "tab");
      b.addEventListener("click", () => selectFloor(key));
      tabsEl.appendChild(b);
    });
  }

  document.querySelectorAll(".hotspot").forEach((h) => {
    h.addEventListener("click", () => {
      selectFloor(h.dataset.floor);
      openView(h.dataset.floor);
    });
  });

  function paintLevel() {
    const f = FLOORS[currentFloor];
    if (!f) return;
    document.getElementById("levelNum").textContent = currentLevel;
    document.getElementById("levelType").textContent = f.label;
    document.getElementById("levelSlider").value = currentLevel;
    document.getElementById("levelBand").style.top = levelTop(currentLevel) + "%";
    document.getElementById("levelMarker").style.top = levelTop(currentLevel) + "%";
    document.getElementById("levelMarkerText").textContent = "Level " + currentLevel;
    document.getElementById("floorView").innerHTML = "View Level " + currentLevel + "&nbsp;&rarr;";
    const livePill = document.getElementById("floorLiveCount");
    if (livePill) {
      livePill.textContent = f.availableCount + (f.availableCount === 1 ? " live home" : " live homes");
    }
  }

  function selectFloor(key, level) {
    const f = FLOORS[key];
    if (!f) return;
    currentFloor = key;
    currentLevel = level || f.repLevel || REP_LEVEL[key] || 12;
    document.getElementById("floorRange").textContent = f.range;
    document.getElementById("floorTitle").textContent = f.title;
    document.getElementById("floorDesc").textContent = f.desc;
    document.getElementById("floorSpecs").innerHTML = f.specs.map((s) =>
      "<li><span>" + esc(s[0]) + "</span><b>" + esc(s[1]) + "</b></li>"
    ).join("");
    const img = document.getElementById("floorImg");
    if (img) { img.src = f.img; img.alt = f.alt; }
    const enter = document.getElementById("floorEnter");
    if (enter) enter.href = waUrl(f.msg.replace("in Kharghar", "around Level " + currentLevel + " in Kharghar"));
    if (tabsEl) {
      tabsEl.querySelectorAll("button").forEach((b) => {
        const on = b.dataset.floor === key;
        b.classList.toggle("active", on);
        b.setAttribute("aria-selected", String(on));
      });
    }
    document.querySelectorAll(".hotspot").forEach((h) => {
      h.classList.toggle("active", h.dataset.floor === key);
    });
    paintLevel();
  }

  const levelSlider = document.getElementById("levelSlider");
  if (levelSlider) {
    levelSlider.addEventListener("input", (e) => {
      const l = parseInt(e.target.value, 10);
      selectFloor(floorForLevel(l), l);
    });
  }

  (function () {
    const box = document.getElementById("facadeBox");
    if (!box) return;
    let dragging = false;
    function pick(e) {
      if (e.target.closest(".hotspot")) return;
      const r = box.getBoundingClientRect();
      const ratio = ((e.clientY - r.top) / r.height) * 100;
      const l = clamp(Math.round(2 + (82 - ratio) * 26 / 62), 2, 28);
      if (l !== currentLevel) selectFloor(floorForLevel(l), l);
    }
    box.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse" || dragging) pick(e); });
    box.addEventListener("pointerdown", (e) => { dragging = true; pick(e); });
    window.addEventListener("pointerup", () => { dragging = false; });
  })();

  if (FLOORS.hill) selectFloor("hill");

  const floorFilterBtn = document.getElementById("floorFilterListings");
  if (floorFilterBtn) {
    floorFilterBtn.addEventListener("click", () => {
      filterState.floor_category = currentFloor;
      filterState.savedOnly = false;
      filterState.page = 1;
      syncFilterControls();
      loadListings();
      document.getElementById("listings").scrollIntoView({ behavior: "smooth" });
    });
  }

  /* ---------------- VIEW INSIDE OVERLAY ---------------- */
  const VIEWS = {
    res2: {
      range: "2 BHK · Family Homes", title: "Evenings by the window",
      desc: "Sunlit living rooms and practical layouts near schools, markets and the station — the family home Kharghar does best.",
      specs: [["Typical homes", "2 BHK family homes"], ["Views", "Open, sunlit aspects"], ["Best for", "Families, first homes"]],
      img: "/static/images/living-room.jpg", alt: "Warm living room with floor-to-ceiling windows at sunset",
      msg: "Hi Tanisha Real Estate, please share available 2 BHK family homes in Kharghar.",
      filter: { property_type: "2 BHK" }
    },
    res3: {
      range: "3 BHK · Hill View", title: "Wake up to the hills",
      desc: "Higher floors, greener views and room for everyone — Kharghar at its calmest, with the hills outside your bedroom window.",
      specs: [["Typical homes", "3 BHK hill-view homes"], ["Views", "Kharghar hills & greenery"], ["Best for", "Growing families, calm mornings"]],
      img: "/static/images/master-bedroom.jpg", alt: "Calm master bedroom with warm wood panelling and city views",
      msg: "Hi Tanisha Real Estate, please share available 3 BHK hill-view homes in Kharghar.",
      filter: { property_type: "3 BHK" }
    },
    respent: {
      range: "Penthouse · Terrace", title: "Dinner above the city",
      desc: "Private terraces and skyline sunsets for those who host as beautifully as they live — the top of Kharghar, all yours.",
      specs: [["Typical homes", "Penthouse / terrace residences"], ["Views", "Skyline & hill panorama"], ["Best for", "Entertaining, privacy, prestige"]],
      img: "/static/images/penthouse-terrace.webp", alt: "Penthouse terrace with dining table and skyline view at dusk",
      msg: "Hi Tanisha Real Estate, please share available penthouse and terrace homes in Kharghar.",
      filter: { floor_category: "penthouse" }
    },
    resrent: {
      range: "Rentals · Ready to Move", title: "Move in this month",
      desc: "Furnished and semi-furnished rentals, verified in person before we show them to you — so what you see is what you move into.",
      specs: [["Typical homes", "Furnished & semi-furnished rentals"], ["Views", "Across Kharghar sectors"], ["Best for", "Professionals & families relocating"]],
      img: "/static/images/kitchen.jpg", alt: "Bright marble kitchen with island counter",
      msg: "Hi Tanisha Real Estate, please share available rental homes in Kharghar.",
      filter: { purpose: "rent" }
    }
  };

  const GALLERY = [
    { img: "/static/images/living-room.jpg", alt: "Living room with floor-to-ceiling windows at sunset" },
    { img: "/static/images/master-bedroom.jpg", alt: "Master bedroom with warm panelling and evening views" },
    { img: "/static/images/penthouse-terrace.webp", alt: "Terrace with dining table and skyline view at dusk" },
    { img: "/static/images/kitchen.jpg", alt: "Bright marble kitchen with island counter" }
  ];

  const viewer = document.getElementById("viewer");
  const thumbsEl = document.getElementById("viewerThumbs");
  let lastFocus = null;
  let activeViewFilter = {};
  let panX = 0, panY = 0;

  if (thumbsEl) {
    GALLERY.forEach((g) => {
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("aria-label", "View: " + g.alt);
      const im = document.createElement("img");
      im.src = g.img; im.alt = "";
      b.appendChild(im);
      b.addEventListener("click", () => setViewerImage(g.img, g.alt));
      thumbsEl.appendChild(b);
    });
  }

  function applyPan() {
    const img = document.getElementById("viewerImg");
    if (img) img.style.transform = "scale(1.35) translate(" + panX + "px," + panY + "px)";
  }

  (function () {
    const stage = document.getElementById("viewerStage");
    if (!stage) return;
    let drag = null;
    stage.addEventListener("pointerdown", (e) => {
      drag = { x: e.clientX, y: e.clientY, px: panX, py: panY };
    });
    stage.addEventListener("pointermove", (e) => {
      if (!drag) return;
      panX = clamp(drag.px + (e.clientX - drag.x) * 0.45, -90, 90);
      panY = clamp(drag.py + (e.clientY - drag.y) * 0.3, -50, 50);
      applyPan();
    });
    ["pointerup", "pointercancel", "pointerleave"].forEach((ev) => {
      stage.addEventListener(ev, () => { drag = null; });
    });
  })();

  function setViewerImage(src, alt) {
    panX = 0; panY = 0; applyPan();
    const img = document.getElementById("viewerImg");
    img.src = src; img.alt = alt || "";
    if (thumbsEl) {
      thumbsEl.querySelectorAll("button").forEach((b, i) => {
        b.classList.toggle("active", GALLERY[i].img === src);
      });
    }
  }

  function openView(key) {
    const v = FLOORS[key] || VIEWS[key];
    if (!v || !viewer) return;
    lastFocus = document.activeElement;
    activeViewFilter = FLOORS[key] ? { floor_category: key } : (v.filter || {});
    document.getElementById("viewerRange").textContent = FLOORS[key] ? ("Level " + currentLevel + " · " + v.range) : v.range;
    document.getElementById("viewerTitle").textContent = v.title;
    document.getElementById("viewerDesc").textContent = v.desc;
    document.getElementById("viewerSpecs").innerHTML = v.specs.map((sp) =>
      "<li><span>" + esc(sp[0]) + "</span><b>" + esc(sp[1]) + "</b></li>"
    ).join("");
    const msg = FLOORS[key] ? v.msg.replace("in Kharghar", "around Level " + currentLevel + " in Kharghar") : v.msg;
    document.getElementById("viewerEnter").href = waUrl(msg);
    setViewerImage(v.img, v.alt);
    viewer.hidden = false;
    viewer.scrollTop = 0;
    requestAnimationFrame(() => viewer.classList.add("open"));
    document.body.style.overflow = "hidden";
    document.getElementById("viewerBack").focus();
  }

  function closeView() {
    if (!viewer) return;
    viewer.classList.remove("open");
    document.body.style.overflow = "";
    setTimeout(() => { viewer.hidden = true; }, reduced ? 0 : 300);
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  document.getElementById("viewerBack")?.addEventListener("click", closeView);
  document.getElementById("viewerClose")?.addEventListener("click", closeView);
  viewer?.addEventListener("click", (e) => { if (e.target === viewer) closeView(); });
  document.getElementById("floorView")?.addEventListener("click", () => openView(currentFloor));
  document.getElementById("viewerFilterBtn")?.addEventListener("click", () => {
    filterState = { ...defaultFilterState(), ...activeViewFilter };
    syncFilterControls();
    closeView();
    loadListings();
    document.getElementById("listings").scrollIntoView({ behavior: "smooth" });
  });
  document.querySelectorAll("[data-view]").forEach((card) => {
    card.addEventListener("click", (e) => {
      e.preventDefault();
      openView(card.dataset.view);
    });
  });

  /* ---------------- MODAL HELPERS ---------------- */
  function openModal(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.hidden = false;
    document.body.style.overflow = "hidden";
  }
  function closeModal(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.hidden = true;
    document.body.style.overflow = "";
  }
  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
  });
  document.querySelectorAll(".modal-backdrop").forEach((bd) => {
    bd.addEventListener("click", (e) => { if (e.target === bd) closeModal(bd.id); });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (viewer && !viewer.hidden) closeView();
    document.querySelectorAll(".modal-backdrop").forEach((bd) => { if (!bd.hidden) closeModal(bd.id); });
  });

  /* ---------------- SHORTLIST & COMPARE ---------------- */
  const SAVED_KEY = "tre_saved_listings_v1";
  let savedIds = [];
  try { savedIds = JSON.parse(localStorage.getItem(SAVED_KEY) || "[]").map(Number).filter(Boolean); } catch { savedIds = []; }
  let compareIds = [];
  let cachedListingsById = {};

  function updateSavedCounters() {
    const count = savedIds.length;
    const navCount = document.getElementById("shortlistCount");
    const inlineCount = document.getElementById("shortlistInlineCount");
    const navBtn = document.getElementById("shortlistNavBtn");
    if (navCount) navCount.textContent = String(count);
    if (inlineCount) inlineCount.textContent = String(count);
    if (navBtn) navBtn.classList.toggle("has-items", count > 0);
  }
  updateSavedCounters();

  function toggleSaved(id) {
    const idx = savedIds.indexOf(id);
    if (idx >= 0) {
      savedIds.splice(idx, 1);
      toast("Removed from shortlist.");
    } else {
      savedIds.push(id);
      toast("Saved to your shortlist!", "ok");
    }
    try { localStorage.setItem(SAVED_KEY, JSON.stringify(savedIds)); } catch {}
    updateSavedCounters();
    if (filterState.savedOnly) loadListings();
    else renderSavedAndCompareStates();
  }

  function updateCompareBar() {
    const bar = document.getElementById("compareBar");
    const countEl = document.getElementById("compareCount");
    if (!bar || !countEl) return;
    countEl.textContent = String(compareIds.length);
    bar.hidden = compareIds.length === 0;
  }

  function toggleCompare(id) {
    const idx = compareIds.indexOf(id);
    if (idx >= 0) {
      compareIds.splice(idx, 1);
    } else {
      if (compareIds.length >= 3) {
        toast("You can compare up to 3 homes at a time.", "err");
        return;
      }
      compareIds.push(id);
    }
    updateCompareBar();
    renderSavedAndCompareStates();
  }

  function renderSavedAndCompareStates() {
    document.querySelectorAll("[data-save-id]").forEach((b) => {
      const id = Number(b.dataset.saveId);
      const active = savedIds.includes(id);
      b.classList.toggle("active", active);
      b.textContent = active ? "♥" : "♡";
      b.title = active ? "Remove from shortlist" : "Save to shortlist";
    });
    document.querySelectorAll("[data-compare-id]").forEach((b) => {
      const id = Number(b.dataset.compareId);
      const active = compareIds.includes(id);
      b.classList.toggle("active", active);
      b.title = active ? "Remove from comparison" : "Compare property";
    });
  }

  document.getElementById("clearCompareBtn")?.addEventListener("click", () => {
    compareIds = [];
    updateCompareBar();
    renderSavedAndCompareStates();
  });

  document.getElementById("openCompareBtn")?.addEventListener("click", async () => {
    if (!compareIds.length) return;
    const box = document.getElementById("compareContent");
    box.innerHTML = "<p style='color:var(--muted)'>Loading comparison…</p>";
    openModal("compareModal");
    try {
      const res = await fetch("/api/listings?status=all&ids=" + encodeURIComponent(compareIds.join(",")));
      const data = await res.json();
      const items = data.items || [];
      if (!items.length) { box.innerHTML = "<p>No items found.</p>"; return; }
      const rows = [
        ["Property", (i) => `<img src="${esc(i.cover_image)}" alt=""><br><strong><a href="/listings/${esc(i.slug)}" style="color:var(--gold2);text-decoration:none">${esc(i.title)}</a></strong>`],
        ["Price", (i) => `<b style="color:var(--gold2);font-family:var(--serif);font-size:20px">${esc(i.price_display)}</b>`],
        ["Purpose", (i) => esc(i.purpose === "rent" ? "Rent" : "Buy")],
        ["Configuration", (i) => esc(i.property_type)],
        ["Area", (i) => esc(i.area_sqft + " sq ft")],
        ["Floor", (i) => esc("Level " + i.floor_level + " / " + i.total_floors + " (" + i.floor_category + ")")],
        ["Sector", (i) => esc(i.sector)],
        ["Society", (i) => esc(i.society_name || "—")],
        ["Furnishing", (i) => esc(i.furnishing)],
        ["Parking", (i) => esc(i.parking)],
        ["Facing", (i) => esc(i.facing)],
        ["Possession", (i) => esc(i.possession)],
      ];
      box.innerHTML = `<table class="compare-table"><tbody>${
        rows.map(([label, fn]) => `<tr><th>${esc(label)}</th>${items.map((it) => `<td>${fn(it)}</td>`).join("")}</tr>`).join("")
      }</tbody></table>`;
    } catch {
      box.innerHTML = "<p style='color:var(--danger)'>Could not load comparison right now.</p>";
    }
  });

  /* ---------------- LIVE LISTINGS EXPLORER ---------------- */
  function defaultFilterState() {
    return {
      purpose: "",
      q: "",
      property_type: "",
      floor_category: "",
      sector: "",
      sort: "featured",
      page: 1,
      limit: 6,
      savedOnly: false
    };
  }
  let filterState = defaultFilterState();

  function syncFilterControls() {
    document.querySelectorAll("#purposePills button").forEach((b) => {
      b.classList.toggle("active", b.dataset.purpose === filterState.purpose);
    });
    const s = document.getElementById("filterSearch");
    if (s) s.value = filterState.q;
    const t = document.getElementById("filterType");
    if (t) t.value = filterState.property_type;
    const fl = document.getElementById("filterFloor");
    if (fl) fl.value = filterState.floor_category;
    const sec = document.getElementById("filterSector");
    if (sec) sec.value = filterState.sector;
    const sort = document.getElementById("filterSort");
    if (sort) sort.value = filterState.sort;
    const savedBtn = document.getElementById("toggleSavedOnlyBtn");
    if (savedBtn) {
      savedBtn.style.borderColor = filterState.savedOnly ? "var(--gold)" : "";
      savedBtn.style.color = filterState.savedOnly ? "var(--gold2)" : "";
    }
  }

  function renderListingCard(item) {
    cachedListingsById[item.id] = item;
    const isSaved = savedIds.includes(item.id);
    const isCmp = compareIds.includes(item.id);
    const badgeClass = item.purpose === "rent" ? "badge-rent" : "badge-buy";
    const statusBadge = item.status !== "available"
      ? `<span class="badge badge-${esc(item.status)}">${esc(item.status)}</span>` : "";
    const featBadge = item.featured ? `<span class="badge badge-featured">Featured</span>` : "";
    const subPrice = item.purpose === "rent" && item.deposit
      ? `Deposit ₹${Number(item.deposit).toLocaleString("en-IN")}`
      : (item.price_per_sqft ? `₹${Number(item.price_per_sqft).toLocaleString("en-IN")} / sq ft` : "");

    return `
      <article class="prop-card">
        <div class="prop-media">
          <a href="/listings/${esc(item.slug)}">
            <img src="${esc(item.cover_image)}" alt="${esc(item.title)}" loading="lazy">
          </a>
          <div class="prop-badges">
            <span class="badge ${badgeClass}">${item.purpose === "rent" ? "Rent" : "Buy"}</span>
            ${featBadge}${statusBadge}
          </div>
          <div class="prop-tools">
            <button type="button" class="icon-btn ${isSaved ? "active" : ""}" data-save-id="${item.id}" aria-label="Save property">${isSaved ? "♥" : "♡"}</button>
            <button type="button" class="icon-btn ${isCmp ? "active" : ""}" data-compare-id="${item.id}" aria-label="Compare property">⇄</button>
          </div>
          <div class="prop-price-tag">${esc(item.price_display)}${subPrice ? `<small>${esc(subPrice)}</small>` : ""}</div>
        </div>
        <div class="prop-body">
          <div class="prop-sector">${esc(item.sector)} · Level ${esc(item.floor_level)} · ${esc(item.floor_category)}</div>
          <h3><a href="/listings/${esc(item.slug)}">${esc(item.title)}</a></h3>
          ${item.society_name ? `<p class="prop-society">${esc(item.society_name)}</p>` : ""}
          <div class="prop-specs">
            <span><strong>${esc(item.property_type)}</strong></span>
            <span><strong>${esc(item.area_sqft)}</strong> sq ft</span>
            <span>${esc(item.furnishing)}</span>
            <span>${esc(item.parking)}</span>
          </div>
          <div class="prop-actions">
            <a class="btn btn-ghost btn-sm" href="/listings/${esc(item.slug)}">View Details</a>
            <button type="button" class="btn btn-gold btn-sm" data-open-visit="${item.id}" data-visit-title="${esc(item.title)}">Book Visit</button>
          </div>
        </div>
      </article>
    `;
  }

  async function loadListings() {
    const grid = document.getElementById("listingsGrid");
    const meta = document.getElementById("resultsMeta");
    const pager = document.getElementById("listingsPagination");
    if (!grid) return;

    if (filterState.savedOnly && savedIds.length === 0) {
      grid.innerHTML = `<div class="empty-state"><h3>Your shortlist is empty</h3><p>Tap the heart icon on any home to save it here for easy comparison.</p><button type="button" class="btn btn-gold btn-sm" id="showAllFromEmpty">Browse All Homes</button></div>`;
      if (meta) meta.innerHTML = "<span>Showing <b>0</b> shortlisted homes</span>";
      if (pager) pager.innerHTML = "";
      document.getElementById("showAllFromEmpty")?.addEventListener("click", () => {
        filterState.savedOnly = false;
        syncFilterControls();
        loadListings();
      });
      return;
    }

    const params = new URLSearchParams();
    params.set("status", "all");
    params.set("page", String(filterState.page));
    params.set("limit", String(filterState.limit));
    params.set("sort", filterState.sort);
    if (filterState.purpose) params.set("purpose", filterState.purpose);
    if (filterState.q) params.set("q", filterState.q);
    if (filterState.property_type) params.set("property_type", filterState.property_type);
    if (filterState.floor_category) params.set("floor_category", filterState.floor_category);
    if (filterState.sector) params.set("sector", filterState.sector);
    if (filterState.savedOnly) params.set("ids", savedIds.join(","));

    try {
      const res = await fetch("/api/listings?" + params.toString());
      const data = await res.json();
      const items = data.items || [];
      if (meta) {
        const label = filterState.savedOnly ? "shortlisted homes" : "matching properties in Kharghar";
        meta.innerHTML = `<span>Showing <b>${items.length}</b> of <b>${data.total}</b> ${label}</span>${
          filterState.floor_category ? `<span>Filtered by floor tier: <b>${esc(filterState.floor_category.toUpperCase())}</b></span>` : ""
        }`;
      }
      if (!items.length) {
        grid.innerHTML = `<div class="empty-state"><h3>No matching homes found</h3><p>Try clearing a filter or send us your exact requirement — we have off-market options too.</p><button type="button" class="btn btn-gold btn-sm" id="resetFromEmpty">Clear Filters</button></div>`;
        document.getElementById("resetFromEmpty")?.addEventListener("click", () => {
          filterState = defaultFilterState();
          syncFilterControls();
          loadListings();
        });
      } else {
        grid.innerHTML = items.map(renderListingCard).join("");
        grid.querySelectorAll("[data-save-id]").forEach((b) =>
          b.addEventListener("click", () => toggleSaved(Number(b.dataset.saveId)))
        );
        grid.querySelectorAll("[data-compare-id]").forEach((b) =>
          b.addEventListener("click", () => toggleCompare(Number(b.dataset.compareId)))
        );
        bindVisitTriggers(grid);
      }

      if (pager) {
        if ((data.pages || 0) <= 1) {
          pager.innerHTML = "";
        } else {
          let html = `<button type="button" data-page="${data.page - 1}" ${data.page <= 1 ? "disabled" : ""}>← Prev</button>`;
          for (let p = 1; p <= data.pages; p++) {
            html += `<button type="button" data-page="${p}" class="${p === data.page ? "active" : ""}">${p}</button>`;
          }
          html += `<button type="button" data-page="${data.page + 1}" ${data.page >= data.pages ? "disabled" : ""}>Next →</button>`;
          pager.innerHTML = html;
          pager.querySelectorAll("button[data-page]").forEach((b) => {
            b.addEventListener("click", () => {
              const p = Number(b.dataset.page);
              if (p >= 1 && p <= data.pages && p !== filterState.page) {
                filterState.page = p;
                loadListings();
                document.getElementById("listings").scrollIntoView({ behavior: "smooth" });
              }
            });
          });
        }
      }
    } catch {
      grid.innerHTML = `<div class="empty-state"><h3>Unable to load listings</h3><p>Please refresh the page or contact us on WhatsApp.</p></div>`;
    }
  }

  document.querySelectorAll("#purposePills button").forEach((b) => {
    b.addEventListener("click", () => {
      filterState.purpose = b.dataset.purpose;
      filterState.page = 1;
      syncFilterControls();
      loadListings();
    });
  });

  let searchTimer = null;
  document.getElementById("filterSearch")?.addEventListener("input", (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      filterState.q = e.target.value.trim();
      filterState.page = 1;
      loadListings();
    }, 240);
  });

  [["filterType", "property_type"], ["filterFloor", "floor_category"], ["filterSector", "sector"], ["filterSort", "sort"]].forEach(([id, key]) => {
    document.getElementById(id)?.addEventListener("change", (e) => {
      filterState[key] = e.target.value;
      filterState.page = 1;
      loadListings();
    });
  });

  document.getElementById("filterReset")?.addEventListener("click", () => {
    filterState = defaultFilterState();
    syncFilterControls();
    loadListings();
  });

  function openShortlistView() {
    filterState.savedOnly = !filterState.savedOnly;
    filterState.page = 1;
    syncFilterControls();
    loadListings();
    document.getElementById("listings").scrollIntoView({ behavior: "smooth" });
  }
  document.getElementById("toggleSavedOnlyBtn")?.addEventListener("click", openShortlistView);
  document.getElementById("shortlistNavBtn")?.addEventListener("click", () => {
    filterState.savedOnly = true;
    filterState.page = 1;
    syncFilterControls();
    loadListings();
    document.getElementById("listings").scrollIntoView({ behavior: "smooth" });
  });

  loadListings();

  /* ---------------- EMI CALCULATOR ---------------- */
  const emiAmount = document.getElementById("emiAmount");
  const emiRate = document.getElementById("emiRate");
  const emiYears = document.getElementById("emiYears");
  function updateEMI() {
    if (!emiAmount || !emiRate || !emiYears) return;
    const P = Number(emiAmount.value);
    const annualRate = Number(emiRate.value);
    const years = Number(emiYears.value);
    const r = annualRate / 12 / 100;
    const n = years * 12;
    const emi = r === 0 ? P / n : (P * r * Math.pow(1 + r, n)) / (Math.pow(1 + r, n) - 1);
    const total = emi * n;
    const interest = total - P;

    document.getElementById("emiAmountOut").textContent = formatINRShort(P);
    document.getElementById("emiRateOut").textContent = annualRate.toFixed(1) + "%";
    document.getElementById("emiYearsOut").textContent = years + " Years";
    document.getElementById("emiMonthlyOut").textContent = "₹" + Math.round(emi).toLocaleString("en-IN");
    document.getElementById("emiPrincipalText").textContent = formatINRShort(P);
    document.getElementById("emiInterestText").textContent = formatINRShort(interest);
    document.getElementById("emiTotalText").textContent = formatINRShort(total);

    const arc = document.getElementById("emiPrincipalArc");
    if (arc && total > 0) {
      const circ = 2 * Math.PI * 48;
      const frac = clamp(P / total, 0, 1);
      arc.setAttribute("stroke-dasharray", circ.toFixed(2));
      arc.setAttribute("stroke-dashoffset", (circ * (1 - frac)).toFixed(2));
    }
  }
  [emiAmount, emiRate, emiYears].forEach((el) => el?.addEventListener("input", updateEMI));
  updateEMI();

  /* ---------------- SITE VISIT MODAL ---------------- */
  const visitDate = document.getElementById("visitDate");
  if (visitDate) {
    const today = new Date();
    const tomorrow = new Date(Date.now() + 86400000);
    visitDate.min = today.toISOString().split("T")[0];
    visitDate.value = tomorrow.toISOString().split("T")[0];
  }

  function bindVisitTriggers(root) {
    root.querySelectorAll("[data-open-visit]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const lid = btn.dataset.openVisit || "";
        const title = btn.dataset.visitTitle || "";
        document.getElementById("visitListingId").value = lid;
        document.getElementById("visitModalSub").textContent = title
          ? "Tour request for: " + title
          : "Choose a convenient date and time — our Kharghar team will confirm promptly.";
        document.getElementById("visitStatus").textContent = "";
        const box = document.getElementById("visitConfirmBox");
        box.hidden = true;
        box.innerHTML = "";
        openModal("visitModal");
      });
    });
  }
  bindVisitTriggers(document);

  document.getElementById("visitForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("visitSubmitBtn");
    const status = document.getElementById("visitStatus");
    const box = document.getElementById("visitConfirmBox");
    btn.disabled = true;
    status.textContent = "Booking your site visit…";
    try {
      const res = await fetch("/api/site-visits", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          listing_id: document.getElementById("visitListingId").value || null,
          name: document.getElementById("visitName").value.trim(),
          phone: document.getElementById("visitPhone").value.trim(),
          email: document.getElementById("visitEmail").value.trim(),
          preferred_date: document.getElementById("visitDate").value,
          preferred_time: document.getElementById("visitTime").value,
          notes: document.getElementById("visitNotes").value.trim()
        })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Could not submit visit request.");
      status.textContent = "";
      box.hidden = false;
      box.innerHTML = `<div class="enquiry-ticket">
        <strong>Visit Requested · ${esc(data.lead_ref)}</strong>
        <p>${esc(data.message)}</p>
        <a class="btn btn-gold btn-sm" href="${esc(data.whatsapp_url)}" target="_blank" rel="noopener">Confirm on WhatsApp →</a>
      </div>`;
      toast("Site visit booked (" + data.lead_ref + ")", "ok");
      e.target.reset();
      if (visitDate) visitDate.value = new Date(Date.now() + 86400000).toISOString().split("T")[0];
    } catch (err) {
      status.textContent = err.message;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  });

  /* ---------------- REVIEW MODAL ---------------- */
  document.getElementById("openReviewBtn")?.addEventListener("click", () => {
    document.getElementById("revStatus").textContent = "";
    openModal("reviewModal");
  });

  document.getElementById("reviewForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("revSubmitBtn");
    const status = document.getElementById("revStatus");
    btn.disabled = true;
    status.textContent = "Submitting review…";
    try {
      const res = await fetch("/api/reviews", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          author_name: document.getElementById("revAuthor").value.trim(),
          role_or_sector: document.getElementById("revRole").value.trim(),
          rating: Number(document.getElementById("revRating").value),
          quote: document.getElementById("revQuote").value.trim()
        })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Could not submit review.");
      status.textContent = data.message;
      toast("Thank you for sharing your review!", "ok");
      e.target.reset();
    } catch (err) {
      status.textContent = err.message;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  });

  /* ---------------- SERVICES PREFILL ---------------- */
  document.querySelectorAll("[data-prefill-intent]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const val = btn.dataset.prefillIntent;
      document.querySelectorAll("#segIntent button").forEach((b) => {
        b.classList.toggle("active", b.dataset.val === val);
      });
      document.getElementById("visit").scrollIntoView({ behavior: "smooth" });
      setTimeout(() => document.getElementById("leadName")?.focus(), 500);
    });
  });

  /* ---------------- ENQUIRY FORM (DB + WHATSAPP) ---------------- */
  function segValue(id) {
    const a = document.querySelector("#" + id + " button.active");
    return a ? (a.dataset.val || a.textContent.trim()) : "";
  }
  ["segIntent", "segType"].forEach((id) => {
    document.querySelectorAll("#" + id + " button").forEach((b) => {
      b.addEventListener("click", () => {
        document.querySelectorAll("#" + id + " button").forEach((x) => x.classList.remove("active"));
        b.classList.add("active");
      });
    });
  });

  function buildDraftText() {
    const intent = segValue("segIntent") || "buy";
    const type = segValue("segType");
    const area = document.getElementById("areaInput")?.value.trim() || "";
    const budget = document.getElementById("budgetInput")?.value.trim() || "";
    const name = document.getElementById("leadName")?.value.trim() || "";
    const phone = document.getElementById("leadPhone")?.value.trim() || "";
    const note = document.getElementById("leadMessage")?.value.trim() || "";
    const verb = intent === "sell" ? "sell my property" : (intent === "rent" ? "rent a home" : "buy a home");
    let msg = "Hi Tanisha Real Estate, I want to " + verb + " in Kharghar.";
    if (type && type !== "Not sure yet") msg += " Looking for: " + type + ".";
    if (area) msg += " Preferred area: " + area + ".";
    if (budget) msg += " Budget: " + budget + ".";
    if (note) msg += " Note: " + note;
    if (name || phone) msg += " Contact: " + [name, phone].filter(Boolean).join(" / ");
    return msg;
  }

  document.getElementById("enquiryForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("enquirySubmitBtn");
    const status = document.getElementById("enquiryStatus");
    const box = document.getElementById("enquiryTicketBox");
    const name = document.getElementById("leadName").value.trim();
    const phone = document.getElementById("leadPhone").value.trim();

    if (name.length < 2) {
      status.textContent = "Please enter your name.";
      document.getElementById("leadName").focus();
      return;
    }
    if (phone.replace(/\D/g, "").length < 10) {
      status.textContent = "Please enter a valid 10-digit phone or WhatsApp number.";
      document.getElementById("leadPhone").focus();
      return;
    }

    btn.disabled = true;
    status.textContent = "Saving your enquiry…";
    box.hidden = true;
    try {
      const res = await fetch("/api/leads", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          phone,
          email: document.getElementById("leadEmail").value.trim(),
          intent: segValue("segIntent") || "buy",
          property_type: segValue("segType"),
          preferred_area: document.getElementById("areaInput").value.trim(),
          budget: document.getElementById("budgetInput").value.trim(),
          message: document.getElementById("leadMessage").value.trim(),
          floor_level: currentLevel,
          source: "enquiry_form"
        })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Could not submit enquiry.");
      status.textContent = "";
      box.hidden = false;
      box.innerHTML = `<div class="enquiry-ticket">
        <strong>Enquiry Saved · Ticket ${esc(data.ref_code)}</strong>
        <p>${esc(data.message)}</p>
        <a class="btn btn-gold btn-sm" href="${esc(data.whatsapp_url)}" target="_blank" rel="noopener">Also Send on WhatsApp →</a>
      </div>`;
      toast("Enquiry saved (" + data.ref_code + ")", "ok");
      e.target.reset();
    } catch (err) {
      status.textContent = err.message;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("saveEnquiry")?.addEventListener("click", () => {
    const content =
      "Tanisha Real Estate enquiry\n\n" +
      buildDraftText() +
      "\n\nSend to: " + PHONE_PRIMARY + " (WhatsApp / call)\nOffice: " + OFFICE_ADDR + "\n";
    const blob = new Blob([content], { type: "text/plain" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "tanisha-real-estate-enquiry.txt";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    document.getElementById("enquiryStatus").textContent = "Copy saved to your device.";
    toast("Enquiry summary downloaded.");
  });
})();
