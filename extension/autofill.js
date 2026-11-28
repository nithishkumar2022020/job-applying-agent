(() => {
  let plan = null;
  let cancelled = false;
  const visible = element => Boolean(element.getClientRects().length) && getComputedStyle(element).visibility !== "hidden";
  function blocked() {
    if (!ApplyRules.supported(location.href)) return "Unsupported site. Open the direct Greenhouse, Lever or Ashby application page; other sites remain manual.";
    if (document.visibilityState === "hidden") return "Tab is not visible. Return to it and preview again.";
    const text = (document.body?.innerText || "").slice(0, 60000).toLowerCase();
    if (/verify (?:that )?you are (?:a )?human|unusual traffic|access denied|too many requests|checking your browser|complete (?:the |this )?(?:captcha|security check)/.test(text)) return "Verification or rate-limit detected. Complete it yourself or wait; no bypass or retries are attempted.";
    if (Array.from(document.querySelectorAll('input[type="password"]')).some(visible)) return "Login required. Sign in yourself on this employer site, then preview again.";
    const challenge = Array.from(document.querySelectorAll('iframe[src*="recaptcha"],iframe[src*="hcaptcha"],iframe[src*="challenges.cloudflare.com"]')).some(visible);
    const solved = Array.from(document.querySelectorAll('[name="g-recaptcha-response"],[name="h-captcha-response"],[name="cf-turnstile-response"]')).some(element => element.value);
    if (challenge && !solved) return "CAPTCHA requires your attention. Complete it yourself; the assistant will not solve or bypass it.";
    return null;
  }
  function labelFor(element) {
    const labelled = (element.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean).map(id => document.getElementById(id)?.textContent || "").join(" ");
    return (Array.from(element.labels || []).map(label => label.textContent).join(" ") || element.getAttribute("aria-label") || labelled || element.placeholder || element.name || element.id || "Unlabelled field").trim().slice(0, 500);
  }
  function contextFor(element) {
    const fieldset = element.closest("fieldset");
    const group = element.closest('[role="group"]');
    return [fieldset?.querySelector("legend")?.textContent, group?.getAttribute("aria-label")].filter(Boolean).join(" ");
  }
  function preview(profile) {
    plan = null;
    const issue = blocked();
    if (issue) return {status:"handoff", message:issue, fields:[], manual:[]};
    const fields = [], manual = [];
    const validated = ApplyRules.validateProfile(profile);
    for (const element of Array.from(document.querySelectorAll("input,textarea,select")).slice(0, 300)) {
      if (!visible(element) || element.disabled || element.readOnly || ["hidden","submit","button","reset"].includes(element.type)) continue;
      const label = labelFor(element);
      if (element.value && !["checkbox","radio"].includes(element.type)) continue;
      const context = contextFor(element);
      const key = ApplyRules.fieldKey(label, element.autocomplete, context);
      const value = validated.fields[key];
      let reason = null;
      if (!key || value === undefined) reason = "Unknown answer; complete manually";
      else if (element.tagName !== "INPUT" || !["text","email","tel","url","number","search"].includes(element.type) || (element.getAttribute("role") && element.getAttribute("role") !== "textbox")) reason = "Upload, dropdown, consent or custom control; complete manually";
      else if (element.maxLength >= 0 && value.length > element.maxLength) reason = "Value exceeds field length";
      else if (element.type === "number" && Number(value) % 1 && (!element.step || element.step === "1")) reason = "Field expects whole years; never round six months to zero or one";
      if (reason) {manual.push({label, reason}); continue;}
      fields.push({id:crypto.randomUUID(), label, key, value, element, context, type:element.type});
    }
    const token = crypto.randomUUID();
    plan = {token, url:location.href, created:Date.now(), fields};
    return {status:"preview", token, url:plan.url, title:document.title, fields:fields.map(({element, ...field}) => field), manual,
      message:fields.length ? "Review every value. Only checked, empty fields will be filled. Employers may autosave entered data." : "No supported empty fields found. Open the application form manually; embedded cross-origin frames and unknown questions require your attention."};
  }
  async function fill(request) {
    if (!plan || request.token !== plan.token || request.approved !== true || Date.now() - plan.created > 300000 || location.href !== plan.url) return {status:"handoff", message:"Preview expired, page changed or approval missing. Preview again.", filled:[]};
    const current = plan;
    plan = null;
    cancelled = false;
    const selected = current.fields.filter(field => request.ids?.includes(field.id));
    if (!selected.length) return {status:"handoff", message:"No approved fields remain. Preview again.", filled:[]};
    const filled = [], skipped = [];
    const preventSubmit = event => {event.preventDefault(); event.stopImmediatePropagation();};
    document.addEventListener("submit", preventSubmit, true);
    const started = Date.now();
    try {
      for (const field of selected) {
        const issue = blocked();
        if (cancelled || issue || location.href !== current.url || Date.now()-started > 45000) return {status:"handoff", message:issue || "Stopped or time limit reached. Preview again to continue.", filled, skipped};
        const element = field.element;
        if (!element.isConnected || !visible(element) || element.value || element.disabled || element.readOnly || element.type !== field.type || labelFor(element) !== field.label || contextFor(element) !== field.context) {skipped.push(field.label + ": changed or already filled"); continue;}
        element.focus();
        let prefix = "";
        const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
        const chunks = element.type === "number" ? [field.value] : Array.from(field.value);
        for (const character of chunks) {
          if (cancelled || location.href !== current.url || blocked() || !element.isConnected || !visible(element) || element.value !== prefix || element.disabled || element.readOnly || element.type !== field.type || labelFor(element) !== field.label || contextFor(element) !== field.context || Date.now()-started > 45000) return {status:"handoff", message:"Page, field or verification state changed; stopped safely. Check any partially filled field.", filled, skipped};
          prefix += character;
          setter.call(element, prefix);
          element.dispatchEvent(new InputEvent("input", {bubbles:true, inputType:"insertText", data:character}));
          await new Promise(resolve => setTimeout(resolve, 65));
        }
        element.dispatchEvent(new Event("change", {bubbles:true}));
        if (element.value !== field.value || !element.checkValidity()) skipped.push(field.label + ": validation needs manual review");
        else filled.push(field.label);
      }
      return {status:"review_required", filled, skipped, message:"Draft fields filled. Review the entire form, upload your resume and answer remaining questions manually. Nothing was clicked or marked submitted."};
    } finally {document.removeEventListener("submit", preventSubmit, true);}
  }
  globalThis.WranglerApply = {preview, fill, cancel:() => {cancelled = true; return {status:"stopping"};}};
})();
