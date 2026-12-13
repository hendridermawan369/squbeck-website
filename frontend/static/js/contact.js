(() => {
  const { $, api, esc, errorBox, download } = window.SQB;
  const form = $("[data-contact-form]"); if (!form) return;
  const out = $("[data-result]");
  const topic = new URLSearchParams(location.search).get("topic");
  if (topic) { const opt = Array.from(form.topic.options).find((o) => o.text === topic); if (opt) form.topic.value = opt.text; }
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    form.querySelectorAll("[aria-invalid]").forEach((el) => el.removeAttribute("aria-invalid"));
    if (!form.checkValidity()) {
      const bad = Array.from(form.elements).filter((el) => el.willValidate && !el.checkValidity());
      bad.forEach((el) => el.setAttribute("aria-invalid", "true"));
      out.innerHTML = errorBox({ message: "Please complete the required fields.", errors: bad.map((el) => ({ field: el.name, message: el.validationMessage })) });
      bad[0].focus(); return;
    }
    const btn = form.querySelector("[type=submit]"); btn.disabled = true; btn.firstChild.textContent = "Sending… ";
    const body = { kind: "contact", contact: { name: form.name.value, email: form.email.value, consent: form.consent.checked },
      company: form.company.value || null, topic: form.topic.value || null, project: form.project.value || null, message: form.message.value, website: form.website.value || null };
    try {
      const res = await api("/api/v1/inquiries/contact", { method: "POST", body: JSON.stringify(body) });
      form.hidden = true;
      out.innerHTML = `<div class="confirm" tabindex="-1"><span class="eyebrow">Message received</span><p class="ref">${esc(res.reference)}</p>
        <p>Keep this reference. We reply by email to <strong>${esc(body.contact.email)}</strong>.</p>
        <div class="btn-row"><button class="btn btn--secondary btn--small" type="button" data-dl>Download a copy</button><a class="btn btn--ghost" href="/portfolio">See completed work</a></div></div>`;
      $("[data-dl]", out).addEventListener("click", () => download(`${res.reference}.md`, res.brief_markdown, "text/markdown"));
      $(".confirm", out).focus();
    } catch (err) {
      out.innerHTML = errorBox(err); out.firstElementChild.focus?.();
      btn.disabled = false; btn.firstChild.textContent = "Send message ";
    }
  });
})();
