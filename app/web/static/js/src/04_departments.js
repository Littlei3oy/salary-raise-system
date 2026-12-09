  // ================= หน่วยงาน =================
  async function loadDepartments() {
    const rows = await api("/api/departments"); // เรียงตามลำดับที่ตั้งไว้แล้ว (sort_order) จาก backend
    const tbody = document.getElementById("deptTableBody");
    tbody.innerHTML = "";
    rows.forEach((d, i) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="row-seq">
          <button class="btn small" data-move="up" data-id="${d.dept_id}" title="ย้ายขึ้น" ${i === 0 ? "disabled" : ""}>▲</button>
          <button class="btn small" data-move="down" data-id="${d.dept_id}" title="ย้ายลง" ${i === rows.length - 1 ? "disabled" : ""}>▼</button>
        </td>
        <td>${d.dept_id}</td>
        <td class="left">${escapeHtml(d.dept_name)}</td>
        <td><button class="btn danger small" data-id="${d.dept_id}">ลบ</button></td>`;
      tr.querySelector("button.btn.danger").addEventListener("click", async () => {
        if (!confirm("ลบหน่วยงานนี้หรือไม่?")) return;
        await api(`/api/departments/${d.dept_id}`, "DELETE");
        await loadDepartments();
        await loadDeptOptions();
        toast("ลบหน่วยงานแล้ว");
      });
      tr.querySelectorAll("button[data-move]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const dir = btn.dataset.move;
          const idx = rows.findIndex((x) => x.dept_id === d.dept_id);
          const swapWith = dir === "up" ? idx - 1 : idx + 1;
          if (swapWith < 0 || swapWith >= rows.length) return;
          const newOrder = rows.map((x) => x.dept_id);
          [newOrder[idx], newOrder[swapWith]] = [newOrder[swapWith], newOrder[idx]];
          try {
            await api("/api/departments/reorder", "POST", { dept_ids: newOrder });
            await loadDepartments();
          } catch (e) {
            toast(e.message, true);
          }
        });
      });
      tbody.appendChild(tr);
    });
    return rows;
  }

  function initDeptTab() {
    document.getElementById("addDeptBtn").addEventListener("click", async () => {
      const input = document.getElementById("deptNameInput");
      const name = input.value.trim();
      if (!name) return toast("กรุณาระบุชื่อหน่วยงาน", true);
      await api("/api/departments", "POST", { name });
      input.value = "";
      await loadDepartments();
      await loadDeptOptions();
      toast("เพิ่มหน่วยงานแล้ว");
    });
  }

  // v1.38.18: จัดการแผนที่ "ตำแหน่ง -> กลุ่มงาน" ได้จากหน้าเว็บโดยตรง — เดิมมีแค่ค่าเริ่มต้นว่างเปล่า
  // (DEFAULT_POSITION_JOB_GROUP_MAP = {}) และไม่มีทางแก้ได้เลยตั้งแต่ฟอร์ม "ข้อมูลพนักงาน" ถูกลบไป
  // (v1.37.79) แผนที่นี้ใช้เป็น fallback ตอนนำเข้า Excel เท่านั้น (ดู resolve_job_group ใน
  // import_data.py) ไม่แก้ข้อมูลพนักงานที่มีอยู่แล้วย้อนหลัง
  function renderPosJobGroupTable() {
    const tbody = document.getElementById("posJobGroupTableBody");
    const entries = Object.entries(positionJobGroupMapCache).sort((a, b) => genericCompare(a[0], b[0]));
    if (!entries.length) {
      tbody.innerHTML = `<tr><td colspan="3" class="empty-state">ยังไม่มีตำแหน่งไหนผูกกลุ่มงานไว้</td></tr>`;
      return;
    }
    tbody.innerHTML = entries.map(([title, gid]) => `
      <tr>
        <td class="left">${escapeHtml(title)}</td>
        <td>${escapeHtml(jobGroupLabel(gid) || gid)}</td>
        <td><button type="button" class="btn danger btn-sm pos-job-group-delete-btn" data-title="${escapeHtml(title)}">ลบ</button></td>
      </tr>`).join("");
  }

  function initPosJobGroupTab() {
    const select = document.getElementById("posJobGroupSelect");
    select.innerHTML = jobGroupOptionsCache.map((g) => `<option value="${g.id}">${escapeHtml(g.label)}</option>`).join("");
    renderPosJobGroupTable();

    document.getElementById("addPosJobGroupBtn").addEventListener("click", async () => {
      const titleInput = document.getElementById("posJobGroupTitleInput");
      const title = titleInput.value.trim();
      if (!title) return toast("กรุณาระบุชื่อตำแหน่ง", true);
      const gid = select.value;
      const updated = { ...positionJobGroupMapCache, [title]: gid };
      await api("/api/employees/position-job-group-map", "PUT", { mapping: updated });
      positionJobGroupMapCache = updated;
      titleInput.value = "";
      renderPosJobGroupTable();
      toast(`ผูก "${title}" กับ "${jobGroupLabel(gid)}" แล้ว`);
    });

    document.getElementById("posJobGroupTableBody").addEventListener("click", async (ev) => {
      const btn = ev.target.closest(".pos-job-group-delete-btn");
      if (!btn) return;
      const title = btn.dataset.title;
      const updated = { ...positionJobGroupMapCache };
      delete updated[title];
      await api("/api/employees/position-job-group-map", "PUT", { mapping: updated });
      positionJobGroupMapCache = updated;
      renderPosJobGroupTable();
      toast(`ลบ "${title}" ออกจากแผนที่แล้ว`);
    });
  }

