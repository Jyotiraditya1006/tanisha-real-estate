/* Tanisha Real Estate — Admin CRM Controller */
(function () {
  "use strict";

  let csrfToken = "";
  let currentUser = null;
  let allListings = [];
  let allLeads = [];
  let formImages = [];

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function toast(msg, type) {
    const w = document.getElementById("toastWrap");
    if (!w) return;
    const el = document.createElement("div");
    el.className = "toast " + (type || "");
    el.textContent = msg;
    w.appendChild(el);
    setTimeout(() => el.remove(), 3800);
  }

  function formatDate(iso) {
    if (!iso) return "—";
    try {
      return new Date(iso).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
    } catch { return iso; }
  }

  async function api(url, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    if (["POST", "PUT", "PATCH", "DELETE"].includes((options.method || "GET").toUpperCase()) && csrfToken) {
      headers["X-CSRF-Token"] = csrfToken;
    }
    const res = await fetch(url, { ...options, headers, credentials: "same-origin" });
    if (res.status === 401 && !url.includes("/api/auth/")) {
      showLogin();
      throw new Error("Session expired. Please sign in again.");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Request failed.");
    return data;
  }

  function showLogin() {
    document.getElementById("loginShell").hidden = false;
    document.getElementById("crmShell").hidden = true;
  }

  function showCRM() {
    document.getElementById("loginShell").hidden = true;
    document.getElementById("crmShell").hidden = false;
    if (currentUser) {
      document.getElementById("welcomeUser").textContent =
        "Signed in as " + currentUser.name + " (" + currentUser.email + ")";
    }
    loadDashboard();
    loadListings();
    loadLeads();
    loadVisits();
    loadReviews();
    loadSettings();
  }

  /* Modals */
  function openModal(id) { document.getElementById(id).hidden = false; }
  function closeModal(id) { document.getElementById(id).hidden = true; }
  document.querySelectorAll("[data-close-modal]").forEach((b) =>
    b.addEventListener("click", () => closeModal(b.dataset.closeModal))
  );
  document.querySelectorAll(".modal-backdrop").forEach((bd) =>
    bd.addEventListener("click", (e) => { if (e.target === bd) closeModal(bd.id); })
  );

  /* Auth */
  document.getElementById("loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("loginErr");
    const btn = document.getElementById("loginBtn");
    errEl.textContent = "";
    btn.disabled = true;
    try {
      const data = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: document.getElementById("loginEmail").value.trim(),
          password: document.getElementById("loginPassword").value
        })
      });
      currentUser = data.user;
      csrfToken = data.csrf_token;
      showCRM();
      toast("Welcome back, " + currentUser.name + "!", "ok");
    } catch (err) {
      errEl.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("logoutBtn").addEventListener("click", async () => {
    try { await api("/api/auth/logout", { method: "POST" }); } catch {}
    currentUser = null;
    csrfToken = "";
    showLogin();
  });

  /* Tabs */
  document.querySelectorAll(".crm-nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.tab;
      document.querySelectorAll(".crm-nav-btn").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".tab-pane").forEach((p) => { p.hidden = p.id !== "tab-" + tab; });
      if (tab === "overview") loadDashboard();
    });
  });

  /* Dashboard */
  async function loadDashboard() {
    try {
      const d = await api("/api/admin/dashboard");
      const k = d.kpis;
      document.getElementById("navListingsCount").textContent = k.total_listings;
      document.getElementById("navNewLeadsCount").textContent = k.new_leads;
      document.getElementById("navVisitsCount").textContent = k.pending_visits;
      document.getElementById("navReviewsCount").textContent = k.pending_reviews;

      document.getElementById("kpiGrid").innerHTML = [
        ["Active Listings", k.available_listings, `${k.buy_listings} Buy · ${k.rent_listings} Rent`],
        ["New Leads", k.new_leads, `${k.total_leads} total enquiries`],
        ["Site Visits", k.pending_visits, "Pending or confirmed"],
        ["Property Views", k.total_views, `${k.won_leads} deals won`],
      ].map(([label, val, sub]) =>
        `<div class="kpi-card"><span>${esc(label)}</span><b>${esc(val)}</b><small>${esc(sub)}</small></div>`
      ).join("");

      const rLeads = d.recent_leads || [];
      document.getElementById("recentLeadsBox").innerHTML = rLeads.length
        ? `<table class="crm-table" style="min-width:480px"><thead><tr><th>Lead</th><th>Intent</th><th>Area / Budget</th><th>Status</th></tr></thead><tbody>${
            rLeads.map((l) => `<tr>
              <td><strong>${esc(l.name)}</strong><br><small style="color:#9ba8be">${esc(l.ref_code)} · ${esc(l.phone)}</small></td>
              <td>${esc(l.intent.toUpperCase())}</td>
              <td>${esc(l.preferred_area || l.property_type || "—")}<br><small style="color:#9ba8be">${esc(l.budget)}</small></td>
              <td><span class="pill pill-${esc(l.status)}">${esc(l.status.replace("_", " "))}</span></td>
            </tr>`).join("")
          }</tbody></table>`
        : "<p style='color:#8390a8'>No leads yet.</p>";

      const maxSec = Math.max(1, ...(d.listings_by_sector || []).map((x) => x.count));
      document.getElementById("sectorChart").innerHTML = (d.listings_by_sector || []).map((x) =>
        `<div class="bar-item"><span>${esc(x.sector)}</span><div class="bar-track"><div class="bar-fill" style="width:${(x.count / maxSec * 100).toFixed(1)}%"></div></div><b style="text-align:right">${x.count}</b></div>`
      ).join("") || "<p style='color:#8390a8'>No data yet.</p>";

      const maxSt = Math.max(1, ...(d.leads_by_status || []).map((x) => x.count));
      document.getElementById("statusChart").innerHTML = (d.leads_by_status || []).map((x) =>
        `<div class="bar-item"><span>${esc(x.status.replace("_", " "))}</span><div class="bar-track"><div class="bar-fill" style="width:${(x.count / maxSt * 100).toFixed(1)}%"></div></div><b style="text-align:right">${x.count}</b></div>`
      ).join("") || "<p style='color:#8390a8'>No leads yet.</p>";

      const visits = d.upcoming_visits || [];
      document.getElementById("upcomingVisitsBox").innerHTML = visits.length
        ? `<table class="crm-table" style="min-width:460px"><thead><tr><th>Visitor</th><th>Date / Time</th><th>Property</th><th>Status</th></tr></thead><tbody>${
            visits.map((v) => `<tr>
              <td><strong>${esc(v.name)}</strong><br><small style="color:#9ba8be">${esc(v.phone)}</small></td>
              <td>${esc(v.preferred_date)}<br><small style="color:#9ba8be">${esc(v.preferred_time)}</small></td>
              <td>${esc(v.listing_title || "General Kharghar Tour")}</td>
              <td><span class="pill pill-${esc(v.status)}">${esc(v.status)}</span></td>
            </tr>`).join("")
          }</tbody></table>`
        : "<p style='color:#8390a8'>No upcoming site visits.</p>";
    } catch (err) {
      toast(err.message, "err");
    }
  }

  /* Listings */
  async function loadListings() {
    try {
      const d = await api("/api/admin/listings");
      allListings = d.items || [];
      renderAdminListings();
    } catch (err) { toast(err.message, "err"); }
  }

  function renderAdminListings() {
    const q = (document.getElementById("adminListingSearch").value || "").trim().toLowerCase();
    const st = document.getElementById("adminListingStatusFilter").value;
    const rows = allListings.filter((it) => {
      if (st && it.status !== st) return false;
      if (q && !(it.title + " " + it.sector + " " + it.society_name + " " + it.property_type).toLowerCase().includes(q)) return false;
      return true;
    });
    const box = document.getElementById("adminListingsTable");
    if (!rows.length) { box.innerHTML = "<p style='color:#8390a8'>No listings match.</p>"; return; }
    box.innerHTML = `<table class="crm-table">
      <thead><tr><th>Photo</th><th>Property</th><th>Price</th><th>Sector / Floor</th><th>Views</th><th>Status</th><th>Actions</th></tr></thead>
      <tbody>${rows.map((it) => `<tr>
        <td><img class="thumb" src="${esc(it.cover_image)}" alt=""></td>
        <td><strong>${esc(it.title)}</strong> ${it.featured ? '<span class="pill pill-reserved" style="margin-left:4px">★</span>' : ""}<br><small style="color:#9ba8be">${esc(it.property_type)} · ${esc(it.purpose.toUpperCase())} · ${it.area_sqft} sq ft</small></td>
        <td><b style="color:#e7c987">${esc(it.price_display)}</b></td>
        <td>${esc(it.sector)}<br><small style="color:#9ba8be">L${it.floor_level} / ${it.total_floors}</small></td>
        <td>${it.view_count}</td>
        <td><span class="pill pill-${esc(it.status)}">${esc(it.status)}</span></td>
        <td><div class="act-btns">
          <a class="act-btn" href="/listings/${esc(it.slug)}" target="_blank" rel="noopener">View</a>
          <button type="button" class="act-btn" data-edit-listing="${it.id}">Edit</button>
          <button type="button" class="act-btn del" data-del-listing="${it.id}">Delete</button>
        </div></td>
      </tr>`).join("")}</tbody></table>`;

    box.querySelectorAll("[data-edit-listing]").forEach((b) =>
      b.addEventListener("click", () => {
        const item = allListings.find((x) => x.id === Number(b.dataset.editListing));
        if (item) openListingModal(item);
      })
    );
    box.querySelectorAll("[data-del-listing]").forEach((b) =>
      b.addEventListener("click", async () => {
        if (!confirm("Delete this listing permanently?")) return;
        try {
          await api("/api/admin/listings/" + b.dataset.delListing, { method: "DELETE" });
          toast("Listing deleted.", "ok");
          loadListings();
          loadDashboard();
        } catch (err) { toast(err.message, "err"); }
      })
    );
  }
  document.getElementById("adminListingSearch").addEventListener("input", renderAdminListings);
  document.getElementById("adminListingStatusFilter").addEventListener("change", renderAdminListings);

  function renderFormImages() {
    const wrap = document.getElementById("lfImageChips");
    wrap.innerHTML = formImages.map((url, idx) =>
      `<div class="img-chip"><img src="${esc(url)}" alt=""><button type="button" data-rm-img="${idx}" title="Remove">✕</button></div>`
    ).join("");
    wrap.querySelectorAll("[data-rm-img]").forEach((b) =>
      b.addEventListener("click", () => {
        formImages.splice(Number(b.dataset.rmImg), 1);
        renderFormImages();
      })
    );
  }

  function openListingModal(item) {
    document.getElementById("listingModalTitle").textContent = item ? "Edit Listing" : "Add New Listing";
    document.getElementById("lfId").value = item ? item.id : "";
    document.getElementById("lfTitle").value = item ? item.title : "";
    document.getElementById("lfSociety").value = item ? item.society_name : "";
    document.getElementById("lfPurpose").value = item ? item.purpose : "buy";
    document.getElementById("lfType").value = item ? item.property_type : "2 BHK";
    document.getElementById("lfSector").value = item ? item.sector : "Sector 6";
    document.getElementById("lfPrice").value = item ? item.price : "";
    document.getElementById("lfDeposit").value = item ? (item.deposit || 0) : 0;
    document.getElementById("lfArea").value = item ? item.area_sqft : "";
    document.getElementById("lfFloorLevel").value = item ? item.floor_level : 12;
    document.getElementById("lfTotalFloors").value = item ? item.total_floors : 28;
    document.getElementById("lfStatus").value = item ? item.status : "available";
    document.getElementById("lfBedrooms").value = item ? item.bedrooms : 2;
    document.getElementById("lfBathrooms").value = item ? item.bathrooms : 2;
    document.getElementById("lfFurnishing").value = item ? item.furnishing : "Semi-Furnished";
    document.getElementById("lfParking").value = item ? item.parking : "1 Covered";
    document.getElementById("lfFacing").value = item ? item.facing : "East";
    document.getElementById("lfPossession").value = item ? item.possession : "Ready to Move";
    document.getElementById("lfRera").value = item ? item.rera_id : "";
    document.getElementById("lfDesc").value = item ? item.description : "";
    document.getElementById("lfHighlights").value = item ? (item.highlights || []).join("\n") : "";
    document.getElementById("lfAmenities").value = item ? (item.amenities || []).join(", ") : "";
    document.getElementById("lfFeatured").checked = item ? Boolean(item.featured) : false;
    formImages = item ? [...(item.images || [])] : ["/static/images/living-room.jpg"];
    renderFormImages();
    openModal("listingModal");
  }

  document.getElementById("addListingBtn").addEventListener("click", () => openListingModal(null));
  document.getElementById("quickAddListingBtn").addEventListener("click", () => openListingModal(null));

  document.getElementById("lfAddImageUrlBtn").addEventListener("click", () => {
    const inp = document.getElementById("lfImageUrlInput");
    const u = inp.value.trim();
    if (!u) return;
    formImages.push(u);
    inp.value = "";
    renderFormImages();
  });

  document.getElementById("lfUploadInput").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const data = await api("/api/admin/uploads", { method: "POST", body: fd });
      formImages.unshift(data.url);
      renderFormImages();
      toast("Image uploaded!", "ok");
    } catch (err) {
      toast(err.message, "err");
    } finally {
      e.target.value = "";
    }
  });

  document.getElementById("listingForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("lfId").value;
    const payload = {
      title: document.getElementById("lfTitle").value.trim(),
      society_name: document.getElementById("lfSociety").value.trim(),
      purpose: document.getElementById("lfPurpose").value,
      property_type: document.getElementById("lfType").value,
      sector: document.getElementById("lfSector").value.trim(),
      price: Number(document.getElementById("lfPrice").value),
      deposit: Number(document.getElementById("lfDeposit").value || 0),
      area_sqft: Number(document.getElementById("lfArea").value),
      floor_level: Number(document.getElementById("lfFloorLevel").value),
      total_floors: Number(document.getElementById("lfTotalFloors").value),
      status: document.getElementById("lfStatus").value,
      bedrooms: Number(document.getElementById("lfBedrooms").value),
      bathrooms: Number(document.getElementById("lfBathrooms").value),
      furnishing: document.getElementById("lfFurnishing").value,
      parking: document.getElementById("lfParking").value.trim(),
      facing: document.getElementById("lfFacing").value.trim(),
      possession: document.getElementById("lfPossession").value.trim(),
      rera_id: document.getElementById("lfRera").value.trim(),
      description: document.getElementById("lfDesc").value.trim(),
      highlights: document.getElementById("lfHighlights").value,
      amenities: document.getElementById("lfAmenities").value,
      featured: document.getElementById("lfFeatured").checked,
      images: formImages
    };
    const btn = document.getElementById("lfSaveBtn");
    btn.disabled = true;
    try {
      await api(id ? "/api/admin/listings/" + id : "/api/admin/listings", {
        method: id ? "PUT" : "POST",
        body: JSON.stringify(payload)
      });
      closeModal("listingModal");
      toast(id ? "Listing updated!" : "New listing published!", "ok");
      loadListings();
      loadDashboard();
    } catch (err) {
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  });

  /* Leads */
  async function loadLeads() {
    const params = new URLSearchParams();
    const st = document.getElementById("adminLeadStatus").value;
    const intent = document.getElementById("adminLeadIntent").value;
    const q = document.getElementById("adminLeadSearch").value.trim();
    if (st) params.set("status", st);
    if (intent) params.set("intent", intent);
    if (q) params.set("q", q);
    try {
      const d = await api("/api/admin/leads?" + params.toString());
      allLeads = d.items || [];
      const box = document.getElementById("adminLeadsTable");
      if (!allLeads.length) { box.innerHTML = "<p style='color:#8390a8'>No leads found.</p>"; return; }
      const statuses = ["new", "contacted", "visit_scheduled", "negotiating", "closed_won", "closed_lost"];
      box.innerHTML = `<table class="crm-table">
        <thead><tr><th>Ref / Date</th><th>Client</th><th>Requirement</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>${allLeads.map((l) => `<tr>
          <td><strong>${esc(l.ref_code)}</strong><br><small style="color:#9ba8be">${formatDate(l.created_at)}</small></td>
          <td><strong>${esc(l.name)}</strong><br><small style="color:#e7c987">${esc(l.phone)}</small></td>
          <td>${esc(l.intent.toUpperCase())} · ${esc(l.property_type || "Any")}<br><small style="color:#9ba8be">${esc(l.preferred_area || l.listing_title || "Kharghar")} ${l.budget ? "· " + esc(l.budget) : ""}</small></td>
          <td><select class="status-select" data-lead-status="${l.id}">${
            statuses.map((s) => `<option value="${s}" ${l.status === s ? "selected" : ""}>${esc(s.replace("_", " ").toUpperCase())}</option>`).join("")
          }</select></td>
          <td><div class="act-btns">
            <button type="button" class="act-btn" data-edit-lead="${l.id}">Notes</button>
            <button type="button" class="act-btn del" data-del-lead="${l.id}">Delete</button>
          </div></td>
        </tr>`).join("")}</tbody></table>`;

      box.querySelectorAll("[data-lead-status]").forEach((sel) =>
        sel.addEventListener("change", async () => {
          try {
            await api("/api/admin/leads/" + sel.dataset.leadStatus, {
              method: "PATCH",
              body: JSON.stringify({ status: sel.value })
            });
            toast("Lead status updated.", "ok");
            loadDashboard();
          } catch (err) { toast(err.message, "err"); }
        })
      );
      box.querySelectorAll("[data-edit-lead]").forEach((b) =>
        b.addEventListener("click", () => {
          const l = allLeads.find((x) => x.id === Number(b.dataset.editLead));
          if (!l) return;
          document.getElementById("leId").value = l.id;
          document.getElementById("leadModalTitle").textContent = l.name;
          document.getElementById("leadModalRef").textContent = l.ref_code + " · " + l.phone;
          document.getElementById("leadDetailsSummary").innerHTML =
            `<strong>Intent:</strong> ${esc(l.intent.toUpperCase())} &nbsp;·&nbsp; <strong>Type:</strong> ${esc(l.property_type || "—")}<br>` +
            `<strong>Area:</strong> ${esc(l.preferred_area || "—")} &nbsp;·&nbsp; <strong>Budget:</strong> ${esc(l.budget || "—")}<br>` +
            (l.email ? `<strong>Email:</strong> ${esc(l.email)}<br>` : "") +
            (l.listing_title ? `<strong>Listing:</strong> ${esc(l.listing_title)}<br>` : "") +
            (l.message ? `<strong>Client Note:</strong> ${esc(l.message)}` : "");
          document.getElementById("leStatus").value = l.status;
          document.getElementById("leAssigned").value = l.assigned_to || "";
          document.getElementById("leNotes").value = l.notes || "";
          openModal("leadModal");
        })
      );
      box.querySelectorAll("[data-del-lead]").forEach((b) =>
        b.addEventListener("click", async () => {
          if (!confirm("Delete this lead permanently?")) return;
          try {
            await api("/api/admin/leads/" + b.dataset.delLead, { method: "DELETE" });
            toast("Lead deleted.", "ok");
            loadLeads();
            loadDashboard();
          } catch (err) { toast(err.message, "err"); }
        })
      );
    } catch (err) { toast(err.message, "err"); }
  }
  ["adminLeadStatus", "adminLeadIntent"].forEach((id) =>
    document.getElementById(id).addEventListener("change", loadLeads)
  );
  let leadSearchTimer = null;
  document.getElementById("adminLeadSearch").addEventListener("input", () => {
    clearTimeout(leadSearchTimer);
    leadSearchTimer = setTimeout(loadLeads, 220);
  });

  document.getElementById("leadEditForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("leId").value;
    try {
      await api("/api/admin/leads/" + id, {
        method: "PATCH",
        body: JSON.stringify({
          status: document.getElementById("leStatus").value,
          assigned_to: document.getElementById("leAssigned").value.trim(),
          notes: document.getElementById("leNotes").value.trim()
        })
      });
      closeModal("leadModal");
      toast("Lead updated.", "ok");
      loadLeads();
      loadDashboard();
    } catch (err) { toast(err.message, "err"); }
  });

  /* Visits */
  async function loadVisits() {
    try {
      const d = await api("/api/admin/visits");
      const rows = d.items || [];
      const box = document.getElementById("adminVisitsTable");
      if (!rows.length) { box.innerHTML = "<p style='color:#8390a8'>No site visits scheduled yet.</p>"; return; }
      const statuses = ["pending", "confirmed", "completed", "cancelled"];
      box.innerHTML = `<table class="crm-table">
        <thead><tr><th>Date &amp; Slot</th><th>Visitor</th><th>Property</th><th>Notes</th><th>Status</th><th>Delete</th></tr></thead>
        <tbody>${rows.map((v) => `<tr>
          <td><strong>${esc(v.preferred_date)}</strong><br><small style="color:#9ba8be">${esc(v.preferred_time)}</small></td>
          <td><strong>${esc(v.name)}</strong><br><small style="color:#e7c987">${esc(v.phone)}</small></td>
          <td>${esc(v.listing_title || "General Kharghar Tour")}${v.lead_ref ? `<br><small style="color:#9ba8be">${esc(v.lead_ref)}</small>` : ""}</td>
          <td><small style="color:#cfd7e4">${esc(v.notes || "—")}</small></td>
          <td><select class="status-select" data-visit-status="${v.id}">${
            statuses.map((s) => `<option value="${s}" ${v.status === s ? "selected" : ""}>${esc(s.toUpperCase())}</option>`).join("")
          }</select></td>
          <td><button type="button" class="act-btn del" data-del-visit="${v.id}">Delete</button></td>
        </tr>`).join("")}</tbody></table>`;

      box.querySelectorAll("[data-visit-status]").forEach((sel) =>
        sel.addEventListener("change", async () => {
          try {
            await api("/api/admin/visits/" + sel.dataset.visitStatus, {
              method: "PATCH",
              body: JSON.stringify({ status: sel.value })
            });
            toast("Visit status updated.", "ok");
            loadDashboard();
          } catch (err) { toast(err.message, "err"); }
        })
      );
      box.querySelectorAll("[data-del-visit]").forEach((b) =>
        b.addEventListener("click", async () => {
          if (!confirm("Delete this site visit?")) return;
          try {
            await api("/api/admin/visits/" + b.dataset.delVisit, { method: "DELETE" });
            toast("Site visit deleted.", "ok");
            loadVisits();
            loadDashboard();
          } catch (err) { toast(err.message, "err"); }
        })
      );
    } catch (err) { toast(err.message, "err"); }
  }

  /* Reviews */
  async function loadReviews() {
    try {
      const d = await api("/api/admin/reviews");
      const rows = d.items || [];
      const box = document.getElementById("adminReviewsTable");
      if (!rows.length) { box.innerHTML = "<p style='color:#8390a8'>No reviews yet.</p>"; return; }
      box.innerHTML = `<table class="crm-table">
        <thead><tr><th>Author</th><th>Rating</th><th>Quote</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>${rows.map((r) => `<tr>
          <td><strong>${esc(r.author_name)}</strong><br><small style="color:#9ba8be">${esc(r.role_or_sector)}</small></td>
          <td style="color:#e7c987;white-space:nowrap">${"★".repeat(r.rating)}</td>
          <td><small style="color:#cfd7e4">${esc(r.quote)}</small></td>
          <td><span class="pill ${r.verified ? "pill-verified" : "pill-pending"}">${r.verified ? "Published" : "Pending"}</span></td>
          <td><div class="act-btns">
            <button type="button" class="act-btn" data-toggle-rev="${r.id}" data-cur="${r.verified ? 1 : 0}">${r.verified ? "Unpublish" : "Approve"}</button>
            <button type="button" class="act-btn del" data-del-rev="${r.id}">Delete</button>
          </div></td>
        </tr>`).join("")}</tbody></table>`;

      box.querySelectorAll("[data-toggle-rev]").forEach((b) =>
        b.addEventListener("click", async () => {
          const next = b.dataset.cur !== "1";
          try {
            await api("/api/admin/reviews/" + b.dataset.toggleRev, {
              method: "PATCH",
              body: JSON.stringify({ verified: next })
            });
            toast(next ? "Review published!" : "Review hidden.", "ok");
            loadReviews();
            loadDashboard();
          } catch (err) { toast(err.message, "err"); }
        })
      );
      box.querySelectorAll("[data-del-rev]").forEach((b) =>
        b.addEventListener("click", async () => {
          if (!confirm("Delete this review?")) return;
          try {
            await api("/api/admin/reviews/" + b.dataset.delRev, { method: "DELETE" });
            toast("Review deleted.", "ok");
            loadReviews();
            loadDashboard();
          } catch (err) { toast(err.message, "err"); }
        })
      );
    } catch (err) { toast(err.message, "err"); }
  }

  /* Settings */
  const SETTING_LABELS = [
    ["brand_name", "Brand Name"],
    ["tagline", "Location Tagline"],
    ["phone_primary", "Primary Phone Display"],
    ["phone_primary_raw", "WhatsApp Number (digits only)"],
    ["phone_alt", "Alternate Phone"],
    ["email", "Contact Email"],
    ["hours", "Business Hours"],
    ["instagram_handle", "Instagram Handle"],
    ["stat_rating", "Hero Rating Stat"],
    ["stat_reviews", "Hero Reviews Stat"],
    ["stat_years", "Hero Years Stat"],
    ["stat_hours", "Hero Hours Stat"],
    ["office_1_name", "Office 1 Name"],
    ["office_1_address", "Office 1 Address"],
    ["office_2_name", "Office 2 Name"],
    ["office_2_address", "Office 2 Address"],
  ];

  async function loadSettings() {
    try {
      const d = await api("/api/admin/settings");
      const s = d.settings || {};
      document.getElementById("settingsFields").innerHTML = SETTING_LABELS.map(([k, label]) =>
        `<div class="field" style="margin-top:0">
          <label for="set_${esc(k)}">${esc(label)}</label>
          <input id="set_${esc(k)}" data-setting-key="${esc(k)}" type="text" value="${esc(s[k] || "")}">
        </div>`
      ).join("");
    } catch (err) { toast(err.message, "err"); }
  }

  document.getElementById("settingsForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {};
    document.querySelectorAll("[data-setting-key]").forEach((inp) => {
      payload[inp.dataset.settingKey] = inp.value.trim();
    });
    try {
      await api("/api/admin/settings", { method: "PUT", body: JSON.stringify(payload) });
      toast("Settings saved!", "ok");
    } catch (err) { toast(err.message, "err"); }
  });

  document.getElementById("passwordForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/auth/password", {
        method: "POST",
        body: JSON.stringify({
          current_password: document.getElementById("curPw").value,
          new_password: document.getElementById("newPw").value
        })
      });
      e.target.reset();
      toast("Password updated successfully!", "ok");
    } catch (err) { toast(err.message, "err"); }
  });

  /* Boot: check session */
  (async function () {
    try {
      const data = await api("/api/auth/me");
      currentUser = data.user;
      csrfToken = data.csrf_token;
      showCRM();
    } catch {
      showLogin();
    }
  })();
})();
