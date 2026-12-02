(() => {
  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/questions.ts
  function detectQuestionText(control) {
    const doc = control.getRootNode();
    if (control.id) {
      const label = doc.querySelector(`label[for="${control.id.replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"]`);
      if (label?.textContent?.trim()) return label.textContent.trim().replace(/\s+/g, " ");
    }
    const parentLabel = control.closest("label");
    if (parentLabel?.textContent?.trim()) return parentLabel.textContent.trim().replace(/\s+/g, " ");
    const labelledBy = control.getAttribute("aria-labelledby");
    if (labelledBy) {
      const text = labelledBy.split(/\s+/).map((id) => doc.getElementById(id)?.textContent?.trim() || "").join(" ").trim();
      if (text) return text.replace(/\s+/g, " ");
    }
    for (let host = doc.host; host; host = host.getRootNode().host) {
      const t = host.getAttribute("label") || host.getAttribute("aria-label") || host.querySelector(':scope > label, :scope > [slot="label"]')?.textContent;
      if (t?.trim()) return t.trim().replace(/\s+/g, " ");
    }
    let container = control.closest("div, section, fieldset, tr, td, li");
    for (let depth = 0; container && depth < 4; depth++, container = container.parentElement?.closest("div, section, fieldset, tr, td, li") ?? null) {
      for (const h of Array.from(container.querySelectorAll('h1, h2, h3, h4, h5, h6, legend, label, p, strong, span, dt, th, [class*="label" i], [class*="question" i], [class*="caption" i]'))) {
        if (depth > 0 && !(h.compareDocumentPosition(control) & 4)) continue;
        if (depth > 0 && h.querySelector("input, select, textarea")) continue;
        const text = h.textContent?.trim() || "";
        if (text.length > 1 && text.length < 240 && (depth > 0 || text.length > 5) && !/characters remaining|optional$|^-+ ?none ?-+$|^(select|choose)\b|^--/i.test(text)) return text.replace(/\s+/g, " ");
      }
    }
    const aria = control.getAttribute("aria-label");
    if (aria && aria.length > 5) return aria.trim();
    if ("placeholder" in control && control.placeholder && control.placeholder.length > 5 && !/^(start typing|type here|select|search|enter)\b/i.test(control.placeholder)) return control.placeholder.trim();
    return "";
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/report.ts
  var ATTR = "data-careeragent-filled";
  var STYLE_ID = "careeragent-autofill-style";
  var AI_ATTR = "data-careeragent-ai";
  function ensureStyle(doc) {
    if (doc.getElementById(STYLE_ID)) return;
    const style = doc.createElement("style");
    style.id = STYLE_ID;
    style.textContent = `
    [${ATTR}] { outline: 2px solid rgba(34, 197, 94, 0.75) !important; outline-offset: 2px !important; transition: outline-color .6s; }
    [data-careeragent-attention] { outline: 2px solid rgba(245, 158, 11, 0.85) !important; outline-offset: 2px !important; }
    [${ATTR}][${AI_ATTR}] { outline: 2px dashed rgba(139, 92, 246, 0.9) !important; }
  `;
    (doc.head || doc.documentElement).appendChild(style);
  }
  function markFilled(el) {
    try {
      ensureStyle(el.ownerDocument);
      el.setAttribute(ATTR, "1");
    } catch {
    }
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/helpers.ts
  function dispatchNativeEvent(element, eventType) {
    try {
      const doc = element.ownerDocument || document;
      const win = doc.defaultView || (typeof window !== "undefined" ? window : null);
      const EventCtor = win?.Event || (typeof Event !== "undefined" ? Event : null);
      if (EventCtor) {
        element.dispatchEvent(new EventCtor(eventType, { bubbles: true, composed: true }));
      } else {
        const evt = doc.createEvent("Event");
        evt.initEvent(eventType, true, true);
        element.dispatchEvent(evt);
      }
    } catch {
      try {
        element.dispatchEvent(new Event(eventType, { bubbles: true }));
      } catch {
      }
    }
  }
  function setNativeValue(element, value) {
    if (element.tagName === "INPUT" && /^(file|checkbox|radio|submit|button|image|reset)$/.test(element.type)) return;
    const prototype = Object.getPrototypeOf(element);
    const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
    const valueSetter = descriptor?.set;
    if (valueSetter) {
      valueSetter.call(element, value);
    } else {
      element.value = value;
    }
    dispatchNativeEvent(element, "input");
    dispatchNativeEvent(element, "change");
    dispatchNativeEvent(element, "blur");
    markFilled(element);
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/geo.ts
  var CITY_ALIASES = { bangalore: "bengaluru", bombay: "mumbai", madras: "chennai", gurgaon: "gurugram", calcutta: "kolkata", "new delhi": "delhi", cochin: "kochi", mysore: "mysuru" };
  var canonicalCity = (c) => {
    const k = c.toLowerCase().trim();
    return CITY_ALIASES[k] ?? k;
  };
  var CITY_IN_TEXT = /\b(bengaluru|bangalore|mumbai|bombay|pune|hyderabad|chennai|madras|new delhi|delhi|gurgaon|gurugram|noida|kolkata|ahmedabad|jaipur|kochi|chandigarh|mohali|indore|coimbatore|trivandrum|mysore|mysuru|san francisco|new york|seattle|austin|london|singapore|dubai|toronto|berlin|amsterdam)\b/i;
  function cityIn(text) {
    const m = text.match(CITY_IN_TEXT);
    return m ? canonicalCity(m[1]) : null;
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/canonical.ts
  var slug = (s) => s.toLowerCase().replace(/[^a-z0-9+#]+/g, "_").replace(/^_+|_+$/g, "");
  var cleanLabel = (label) => label.replace(/\u00a0/g, " ").replace(/\s+/g, " ").replace(/[\s*.:]+$/, "").replace(/\s*\((optional|required)\)\s*$/i, "").trim().toLowerCase();
  var detail = (s) => s.replace(/\(.*?\)/g, " ").replace(/[?:.!]+/g, " ").replace(/^\s*(the|a|an)\s+/, "").replace(/[^a-z0-9+#./ -]+/g, " ").replace(/\s+/g, " ").trim();
  var GENERIC_EXPERIENCE = /^(professional|work|working|industry|overall|total|full[- ]time|relevant|it|corporate|post[- ]qualification|years?|yrs|months?)?$/;
  var FREE_TEXT = /^(why|describe|tell us|explain|share (an|a|one|some)|walk us|give (us )?an example|what (motivates|excites|interests|draws)|please (describe|explain|elaborate|tell))\b/;
  var RULES = [
    // Consent, privacy and legal acknowledgements: the user's call, always.
    [/\b(consent|privacy|acknowledg|i agree|agree to|terms and conditions|terms of (use|service)|opt[- ]?in|whatsapp|confidential information|gdpr|data protection|record(ing)? (my|the|of) interview|sanction|embargo|cuba|north korea|crimea|background (check|verification)|certify that|attest)/, "consent"],
    [/if you selected a response to the prior question/, "user"],
    // EEO and demographics.
    [/sexual orientation/, "eeo:orientation"],
    [/transgender/, "eeo:transgender"],
    [/\bgender\b|\bsex\b/, "eeo:gender"],
    [/hispanic|latin[oax]\b/, "eeo:hispanic"],
    [/\brace\b|ethnic/, "eeo:race"],
    [/veteran/, "eeo:veteran"],
    [/disabilit/, "eeo:disability"],
    [/pronoun/, "eeo:pronouns"],
    [/date of birth|\bdob\b|\bage\b|marital|religion|\bcaste\b|aadhaa?r|\bpan\b|passport/, "user"],
    // About this employer and the people in it, not about the candidate in general.
    [/relative|family|anyone (at|in|from|who works|working)|associated with anyone|know anyone|referred by|referr(al|er) (name|code|email)|government (employee|official)|public official|conflict of interest/, "user"],
    [/currently work for|(ever|previously|before) (worked|been employed|been an employee|interned)|have you worked (for|at|with) (?!a |an |any )|worked (for|at) .+ (before|previously|in the past)|been employed by|former employee|ex-?employee/, "saved:worked_here_before"],
    // Work authorization: the need for a visa or sponsorship is checked before authorization, since "require a work
    // permit, visa or right to work support" mentions the right to work too.
    [/without (the need for |needing |requiring )?(any |a )?(visa |employer |company )?sponsor/, "workAuthorization"],
    [/(requir|need)\w*\b.*\b(visa|permit|sponsor)|\bsponsor/, "requiresSponsorship"],
    [/authori[sz]ed to work|legal(ly)? (right|authori[sz]|eligible|able|permitted|entitled)|right to work|eligib\w* to work|work authori[sz]ation|permitted to work|entitled to work/, "workAuthorization"],
    // Where the candidate heard of the job.
    [/how did you (hear|learn|come to know|come across|find|get to know|discover)|where did you (hear|find|learn|see|come across)|how (did )?(you )?(got|get|came|come) to know|source of (this )?(application|hire|candidate)|referral source|^source$|^how did you hear/, "saved:source_how_heard"],
    // Contact.
    [/preferred (first )?name|nick ?name|known as|name you go by/, "firstName"],
    [/^(legal )?first name|given name|forename|^first$/, "firstName"],
    [/^(legal )?(last|family) name|surname|^last$/, "lastName"],
    [/^(your |full |legal |candidate'?s? |applicant'?s? )?(full )?name( \(.*\))?$|^name of (the )?(candidate|applicant)/, "fullName"],
    [/phone (device )?type|type of phone|contact number type|^phone number type/, "phoneType"],
    [/e-?mail/, "email"],
    [/phone|mobile|contact (number|no)|telephone|\bcell\b/, "phone"],
    [/^.{0,30}linked ?in.{0,30}$|linked ?in.*\b(url|profile|link|handle|id)\b/, "linkedinUrl"],
    [/^.{0,30}git ?hub.{0,30}$|git ?hub.*\b(url|profile|link|handle|username)\b/, "githubUrl"],
    [/portfolio|personal (website|site|url|page)|^website|^web ?site|^blog|^other (website|url|link)|^url$/, "portfolioUrl"],
    [/^(resume|cv|résumé)/, "resume"],
    [/graduation (year|date)|year of (graduation|passing|completion)|passing year|year passed|batch year/, "gradYear"],
    // Compensation.
    [/(expect|desired|expectation|asking)\w*.*\b(ctc|salary|compensation|pay|package|remuneration|lpa|ote)\b|\b(ctc|salary|compensation|package|remuneration)\b.*\b(expect|desired)/, "expectedCtcLpa"],
    [/(current|present|existing|last drawn|latest|annual)\w*.*\b(ctc|salary|compensation|package|remuneration|fixed pay|ote)\b|\bctc\b/, "currentCtcLpa"],
    // Notice period and availability.
    // The dates of the job in an employment-history block ("Start date month", "End date year"): from the resume, not the
    // date the candidate could join.
    [/^(job |employment |role )?(start|from)( date)?\W*(month|mm)$|^(month|mm)\W*(of )?(job |employment )?(start|from)( date)?$/, "jobStartMonth"],
    [/^(job |employment |role )?(start|from)( date)?\W*(year|yyyy)$|^(year|yyyy)\W*(of )?(job |employment )?(start|from)( date)?$/, "jobStartYear"],
    [/^(job |employment |role )?(end|to)( date)?\W*(month|mm)$|^(month|mm)\W*(of )?(job |employment )?(end|to)( date)?$/, "jobEndMonth"],
    [/^(job |employment |role )?(end|to)( date)?\W*(year|yyyy)$|^(year|yyyy)\W*(of )?(job |employment )?(end|to)( date)?$/, "jobEndYear"],
    // A date the form wants ("Earliest start date", "Last working day"): not the notice period in days.
    [/last working (day|date)/, "lastWorkingDay"],
    [/(start|joining|availability|available from) date|date (of joining|you can (start|join))|^available from/, "availableFrom"],
    [/(available|able|ready) to join immediately|join immediately|immediate joiner|immediately available|can you join immediately/, "noticeDays"],
    [/current availability|availability to (start|join)/, "saved:start_availability"],
    [/notice period|notice \(?in|how soon can you (join|start)|joining time|available to join|days to join|serving notice|earliest (start|joining)|when can you (join|start)|^notice$/, "noticeDays"],
    // Experience. Skill-specific questions get their own key per skill; total experience only when nothing narrows it.
    [/^(do|have) you (have )?(any |prior |previous |hands[- ]on |relevant |working )?experience (in|with|of|on|using|working with) (.+)$/, (m) => detail(m[5]) ? `saved:experience_in_${slug(detail(m[5]))}` : void 0],
    [/relevant (professional |work |industry )?experience/, "relevantYoe"],
    [/(?:years?|yrs)\b.*\bexperience\b.*?\b(?:in|with|using|on|as|of|working (?:in|with|on))\s+(.+)$|experience (?:in|with|using|on|as)\s+(.+)$|years of (.+?) experience/, (m) => {
      const d = detail(m[1] ?? m[2] ?? m[3] ?? "");
      return GENERIC_EXPERIENCE.test(d) ? void 0 : `saved:skill_years_${slug(d)}`;
    }],
    [/\b(total|overall)\b.*\bexperi|years of (professional |work |industry |full[- ]time )?experience|^(work |total |professional )?experience( \(.*\))?$|\byoe\b|experinece|^experience (in )?(years|yrs)\b/, "totalYoe"],
    // Current employer and title.
    [/current (company|employer|organi[sz]ation|firm|workplace)|present (company|employer|organi[sz]ation)|currently (working|employed) (at|with|for)|most recent (employer|company)|current or (previous|most recent|last) (employer|company)|(previous|last) employer|firm you'?re (part of|with)|employer name|company name|name of (your )?(current )?(company|employer|organi[sz]ation)/, "currentCompany"],
    [/^(this is )?(my )?(current|present)( role| job| position)?$|^i (currently )?(work|am working) (here|there)|^i currently work/, "jobCurrent"],
    [/^(what is |what's |please (share|enter|mention|provide) )?(your )?(current|present) (job )?(title|designation|role|position)\b\s*\??$|current or (previous|most recent|last) (job )?title|most recent (job )?title|^(job )?title$|^designation$/, "currentTitle"],
    // Location, in the shape asked for.
    [/preferred (work |job |base )?(location|city|cities|place)|location preference|where would you like to (work|be based)|(preferred|desired) (work )?location/, "preferredLocation"],
    [/city and state|city, state|city\/state/, "location"],
    [/countr(y|ies) .*(anticipate|plan|intend|expect)\w* (to )?work/, "country"],
    [/countr(y|ies) (where|in which) you (currently )?(reside|live|are based|are located)|country of residence|^(current )?country( ?\/ ?region)?( of residence)?$|residing country|which country (do|are) you/, "country"],
    [/^state\b|state\/province|^province|state of residence/, "location"],
    [/location \(city\)|^city\b|current city|city of residence|which city (do|are) you|^home ?town/, "city"],
    [/current location|^location$|^your location|where are you (currently )?(located|based)|primary residence|place of residence|residential (location|city)|where do you (currently )?live|^current address$|^location \(/, "location"],
    [/home address|street address|^address( line)?/, "address"],
    // Work arrangement: one key per city or day count, since the answer differs.
    [/office|on-?site|in-person|hybrid/, (_m, l) => {
      if (/remote/.test(l) && !/office|on-?site/.test(l)) return void 0;
      const city = cityIn(l);
      if (city) return `saved:office_in_${slug(city)}`;
      const days = l.match(/(\d)\s*(?:days?|x)\s*(?:a|per|in a|\/)\s*week/);
      return days ? `saved:office_${days[1]}_days_a_week` : "saved:office_ok";
    }],
    [/work remotely|remote (work|location|role)|work from home/, "saved:remote_preference"],
    [/relocat/, (_m, l) => cityIn(l) ? `saved:relocate_to_${slug(cityIn(l))}` : "willingToRelocate"],
    [/rotational shift|rotating shift|24 ?x ?7|24\/7/, "saved:rotational_shift_ok"],
    [/night shift|(namer|north american?|us|uk|emea|est|pst) (hours|time ?zone|shift)|\d ?pm to \d/, "saved:night_shift_ok"],
    [/career stage/, "saved:career_stage"],
    [/current industry|^industry$/, "saved:industry"],
    [/(highest|level of) (education|qualification|degree)|highest degree/, "degree"]
  ];
  function canonicalKey(label) {
    const l = cleanLabel(label);
    if (!l || FREE_TEXT.test(l)) return null;
    for (const [re, key] of RULES) {
      const m = l.match(re);
      if (!m) continue;
      const k = typeof key === "function" ? key(m, l) : key;
      if (k) return k;
    }
    return null;
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/fields.ts
  function deepQueryAll(root, selector) {
    const out = Array.from(root.querySelectorAll(selector));
    for (const el of Array.from(root.querySelectorAll("*"))) if (el.shadowRoot) out.push(...deepQueryAll(el.shadowRoot, selector));
    return out;
  }
  var SKIP_TYPES = /* @__PURE__ */ new Set(["hidden", "submit", "button", "reset", "image", "file", "password", "search"]);
  var PLACEHOLDER_OPTION = /^(select|choose|pick|please select|--|—|-)\b|^\s*$|^select\.\.\.$/i;
  var optText = (s) => (s || "").replace(/\u00a0/g, " ").replace(/\s+/g, " ").trim();
  var isYesNo = (t) => /^(yes|no)$/i.test(t.trim());
  function comboboxValue(input) {
    return optText(input.closest('[class*="control"]')?.querySelector('[class*="singleValue"], [class*="single-value"], [class*="multiValue"]')?.textContent) || input.value?.trim() || "";
  }
  function labelOfChoice(input) {
    const doc = input.getRootNode();
    const l = input.closest("label") || (input.id ? doc.querySelector(`label[for="${cssEscape(input.id)}"]`) : null);
    return optText(l?.textContent) || optText(input.getAttribute("aria-label")) || optText(input.value);
  }
  var cssEscape = (s) => s.replace(/["\\]/g, "\\$&");
  function groupQuestionText(controls) {
    const first = controls[0];
    const doc = first.ownerDocument;
    const group = first.closest('fieldset, [role="radiogroup"], [role="group"]');
    if (group) {
      const legend = group.querySelector("legend");
      if (legend && optText(legend.textContent)) return optText(legend.textContent);
      const by = group.getAttribute("aria-labelledby");
      const t = by ? optText(by.split(/\s+/).map((id) => doc.getElementById(id)?.textContent || "").join(" ")) : "";
      if (t) return t;
      if (group.getAttribute("aria-label")) return optText(group.getAttribute("aria-label"));
    }
    const own = new Set(controls);
    const isOptionLabel = (el) => controls.some((c) => el.contains(c) || el.tagName === "LABEL" && el.htmlFor && el.htmlFor === c.id);
    let node = first.parentElement;
    for (let depth = 0; node && depth < 6; depth++, node = node.parentElement) {
      const cands = Array.from(node.querySelectorAll("label, legend, h1, h2, h3, h4, h5, h6, p, span, strong, div"));
      for (const el of cands) {
        if (own.has(el) || isOptionLabel(el) || el.querySelector("input, select, textarea, button")) continue;
        if (!(el.compareDocumentPosition(first) & 4)) continue;
        const t = optText(el.textContent);
        if (t.length > 2 && t.length < 400 && !/^(required|optional|\*)$/i.test(t)) return t;
      }
    }
    return "";
  }
  function withCurrency(input, label) {
    if (!label || /\b(inr|usd|eur|lpa|lakhs?|rupees)\b|₹|\$/i.test(label)) return label;
    let box = input.parentElement;
    for (let i = 0; box && i < 3; i++, box = box.parentElement) {
      const inputs = box.querySelectorAll("input");
      const selects = box.querySelectorAll("select");
      if (inputs.length + selects.length > 2) break;
      const cur = Array.from(inputs).find((r) => r !== input && r.readOnly && /^(INR|USD|EUR|GBP|SGD|AED|₹|\$)$/.test(r.value.trim()))?.value.trim() || // A currency picker beside the amount: rupees when it offers INR and nothing else is picked yet.
      (selects[0] && (!selects[0].value || selects[0].value === "INR") && Array.from(selects[0].options).some((o) => o.value === "INR") ? "INR" : "");
      if (cur) return `${label} (${cur})`;
    }
    return label;
  }
  var visible = (el) => !el.hidden && el.getAttribute("aria-hidden") !== "true";
  function collectQuestions(doc) {
    const out = [];
    const grouped = /* @__PURE__ */ new Set();
    for (const row of deepQueryAll(doc, "div, span, fieldset")) {
      const buttons = Array.from(row.children).filter((c) => c.tagName === "BUTTON");
      if (buttons.length !== 2 || !buttons.every((b) => isYesNo(optText(b.textContent)))) continue;
      const entry = row.closest('[class*="fieldEntry"], .ashby-application-form-field-entry, .field, [class*="field"]') || row.parentElement;
      entry?.querySelectorAll('input[type="checkbox"]').forEach((c) => grouped.add(c));
      out.push({ label: groupQuestionText(buttons), kind: "buttons", el: buttons[0], controls: buttons, options: buttons.map((b) => optText(b.textContent)), required: !!entry?.querySelector('[required], [aria-required="true"], [class*="required"]') });
    }
    for (const el of deepQueryAll(doc, "input, textarea, select")) {
      if (grouped.has(el)) continue;
      const input = el;
      if (input.disabled || el.tagName === "INPUT" && SKIP_TYPES.has(input.type)) continue;
      if (el.getAttribute("aria-hidden") === "true" && el.getAttribute("tabindex") === "-1") continue;
      const required = el.hasAttribute("required") || el.getAttribute("aria-required") === "true";
      if (input.type === "radio" || input.type === "checkbox") {
        const group = input.name ? Array.from(input.getRootNode().querySelectorAll(`input[type="${input.type}"][name="${cssEscape(input.name)}"]`)) : [input];
        group.forEach((g) => grouped.add(g));
        const options = group.map(labelOfChoice);
        const own = group.length === 1 && input.type === "checkbox";
        const label = own ? canonicalKey(options[0]) === "jobCurrent" ? options[0] : groupQuestionText(group) || options[0] : groupQuestionText(group);
        out.push({ label, kind: input.type, el: group[0], controls: group, options, required: required || group.some((g) => g.required) });
        continue;
      }
      if (el.tagName === "SELECT") {
        const s = el;
        out.push({ label: detectQuestionText(s), kind: "select", el, controls: [el], options: Array.from(s.options).map((o) => optText(o.text)), required });
        continue;
      }
      if (input.readOnly || !visible(el) && !el.closest('[class*="select"]')) continue;
      const kind = el.tagName === "TEXTAREA" ? "textarea" : input.getAttribute("role") === "combobox" ? "combobox" : input.type === "number" ? "number" : "text";
      out.push({ label: withCurrency(input, detectQuestionText(input)), kind, el, controls: [el], options: [], required });
    }
    for (const el of deepQueryAll(doc, DROPDOWN)) {
      if (el.tagName === "INPUT" || el.hasAttribute("disabled") || el.getAttribute("aria-disabled") === "true" || !visible(el)) continue;
      const label = detectQuestionText(el);
      if (!label) continue;
      out.push({ label, kind: "dropdown", el, controls: [el], options: [], required: el.getAttribute("aria-required") === "true" || el.hasAttribute("required") });
    }
    return out;
  }
  var DROPDOWN = 'button[aria-haspopup="listbox"], mat-select, [role="combobox"][aria-haspopup="listbox"]:not(input), [role="button"][aria-haspopup="listbox"]';
  function dropdownValue(el) {
    const own = el.querySelector('.mat-select-value-text, [class*="singleValue"], [class*="single-value"], [class*="selected-value"]');
    if (own?.textContent?.trim()) return optText(own.textContent);
    if (el.querySelector('[class*="placeholder"]')) return "";
    const t = optText(el.textContent);
    return PLACEHOLDER_OPTION.test(t) ? "" : t;
  }
  var pressed = (b) => b.getAttribute("aria-pressed") === "true" || b.getAttribute("aria-checked") === "true" || b.getAttribute("data-state") === "on" || /(^|[\s_-])(active|selected|checked|isSelected)/i.test(b.className);
  function readValue(q) {
    switch (q.kind) {
      case "select": {
        const s = q.el;
        const o = s.options[s.selectedIndex];
        return o && o.value !== "" && !PLACEHOLDER_OPTION.test(optText(o.text)) ? optText(o.text) : "";
      }
      case "radio":
      case "checkbox":
        return q.controls.map((c, i) => c.checked ? q.options[i] : "").filter(Boolean).join(" | ");
      case "buttons": {
        const i = q.controls.findIndex(pressed);
        return i >= 0 ? q.options[i] : "";
      }
      case "combobox":
        return comboboxValue(q.el);
      case "dropdown":
        return dropdownValue(q.el);
      default:
        return q.el.value.trim();
    }
  }
  var norm = (s) => s.toLowerCase().replace(/[^a-z0-9+]+/g, " ").trim();
  var DECLINE = /decline|prefer not|don'?t wish|do not wish|not wish to|not to (say|disclose|answer|self)|rather not|choose not|not specified/i;
  function parseRange(option) {
    const s = option.toLowerCase().replace(/,/g, "");
    if (/\bimmediate|\bfresher\b|^none$|no experience|^nil$/.test(s)) return [0, 0];
    let m = s.match(/(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)/);
    if (m) return [+m[1], +m[2]];
    m = s.match(/(?:under|less than|below|up ?to|upto|<)\s*(\d+(?:\.\d+)?)/);
    if (m) return [0, +m[1] - 1e-9];
    m = s.match(/(?:above|more than|over|greater than|>)\s*(\d+(?:\.\d+)?)/);
    if (m) return [+m[1] + 1e-9, Infinity];
    m = s.match(/(\d+(?:\.\d+)?)\s*\+/);
    if (m) return [+m[1], Infinity];
    m = s.match(/^\s*(\d+(?:\.\d+)?)\s*(years?|yrs?|days?|months?|l|lpa|lakhs?|lacs?)?\s*$/);
    if (m) return [+m[1], +m[1]];
    return null;
  }
  function pickOption(options, a) {
    const n = options.map((o) => norm(o));
    const real = (i) => !PLACEHOLDER_OPTION.test(options[i]);
    const unique = (pred) => {
      const hits = n.map((o, i) => real(i) && pred(o, i) ? i : -1).filter((i) => i >= 0);
      return hits.length === 1 ? hits[0] : -1;
    };
    if (a.exact) {
      const i = n.indexOf(norm(a.text));
      if (i >= 0) return i;
      return DECLINE.test(a.text) ? unique((_o, j) => DECLINE.test(options[j])) : -1;
    }
    if (a.yes !== void 0) {
      const re = a.yes ? /^yes\b/ : /^no\b/;
      const i = unique((o) => re.test(o));
      if (i >= 0) return i;
    }
    if (a.num !== void 0) {
      let ranges = options.map((o, i) => real(i) ? parseRange(o) : null);
      if (ranges.some(Boolean)) {
        let v = a.num;
        const nums = ranges.filter((r) => !!r).flatMap((r) => r.filter(Number.isFinite));
        if (nums.length && Math.max(...nums) >= 1e3 && v < 1e3) v *= 1e5;
        let best = -1;
        const covers = (r, x) => !!r && x >= r[0] && x <= r[1];
        if (!ranges.some((r) => covers(r, v)) && !Number.isInteger(v)) v = Math.floor(v);
        ranges.forEach((r, i) => {
          if (!r || v < r[0] || v > r[1]) return;
          const b = best >= 0 ? ranges[best] : null;
          if (!b || r[0] > b[0] || r[0] === b[0] && r[1] - r[0] < b[1] - b[0]) best = i;
        });
        if (best >= 0) return best;
        ranges = [];
      }
    }
    for (const t of [a.text, ...a.alts || []].map(norm).filter(Boolean)) {
      const eq = unique((o) => o === t);
      if (eq >= 0) return eq;
      if (a.prefix) {
        const own = options.findIndex((o, j) => real(j) && norm(o.split(",")[0]) === t);
        if (own >= 0) return own;
        const i = n.findIndex((o, j) => real(j) && o.startsWith(t));
        if (i >= 0) return i;
        continue;
      }
      const sw = unique((o) => o.startsWith(t + " ") || t.startsWith(o + " "));
      if (sw >= 0) return sw;
      const has = unique((o) => new RegExp(`\\b${t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`).test(o));
      if (has >= 0) return has;
    }
    return -1;
  }
  var sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function comboboxOptions(input, waitMs = 300) {
    const doc = input.ownerDocument;
    const win = doc.defaultView;
    if (!win) return [];
    input.focus();
    if (input.getAttribute("aria-expanded") !== "true") {
      for (const type of ["mousedown", "mouseup", "click"]) input.dispatchEvent(new win.MouseEvent(type, { bubbles: true, cancelable: true, button: 0 }));
    }
    let opts = [];
    for (let t = 0; t < 3 && !opts.length; t++) {
      await sleep(waitMs);
      const listId = input.getAttribute("aria-controls") || input.getAttribute("aria-owns");
      const root = input.getRootNode();
      const scope = listId && (root.getElementById(listId) || doc.getElementById(listId)) || input.closest('.select-shell, [class*="fieldEntry"], .field-wrapper, [role="group"]');
      opts = scope ? Array.from(scope.querySelectorAll('[role="option"]')).map((o) => optText(o.textContent)).filter(Boolean) : [];
    }
    input.dispatchEvent(new win.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    input.blur();
    await sleep(60);
    if (input.getAttribute("aria-expanded") === "true") {
      doc.body.dispatchEvent(new win.MouseEvent("mousedown", { bubbles: true, cancelable: true, button: 0 }));
      await sleep(60);
      if (input.getAttribute("aria-expanded") === "true") for (const type of ["mousedown", "mouseup", "click"]) input.dispatchEvent(new win.MouseEvent(type, { bubbles: true, cancelable: true, button: 0 }));
    }
    return opts;
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/platform.ts
  var HOSTS = [
    [/(^|\.)myworkdayjobs\.com$|(^|\.)myworkdaysite\.com$/, "workday"],
    [/(^|\.)oraclecloud\.com$/, "oracle"],
    [/(^|\.)successfactors\.(com|eu)$|(^|\.)sapsf\.(com|eu)$|(^|\.)jobs2web\.com$/, "successfactors"],
    [/(^|\.)smartrecruiters\.com$/, "smartrecruiters"],
    [/(^|\.)greenhouse\.io$/, "greenhouse"],
    [/(^|\.)lever\.co$/, "lever"],
    [/(^|\.)ashbyhq\.com$/, "ashby"],
    [/(^|\.)icims\.com$/, "icims"],
    [/(^|\.)taleo\.net$/, "taleo"],
    [/(^|\.)peoplestrong\.com$/, "peoplestrong"],
    [/(^|\.)paylocity\.com$/, "paylocity"],
    [/(^|\.)workable\.com$/, "workable"],
    [/(^|\.)ripplehire\.com$/, "ripplehire"],
    [/(^|\.)applytojob\.com$|(^|\.)jazz\.co$/, "jazzhr"],
    [/(^|\.)darwinbox\.(in|com)$/, "darwinbox"],
    [/(^|\.)keka\.com$/, "keka"],
    [/(^|\.)teamtailor\.com$/, "teamtailor"],
    [/(^|\.)zohorecruit\.(com|in)$|(^|\.)zrecruit\.(com|in)$/, "zohorecruit"],
    [/(^|\.)breezy\.hr$/, "breezy"],
    [/(^|\.)recruitee\.com$/, "recruitee"],
    [/(^|\.)freshteam\.com$/, "freshteam"],
    [/(^|\.)jobvite\.com$/, "jobvite"],
    [/(^|\.)pinpointhq\.com$/, "pinpoint"],
    [/(^|\.)rippling\.com$/, "rippling"],
    [/(^|\.)bamboohr\.com$/, "bamboohr"],
    [/(^|\.)personio\.(de|com)$/, "personio"],
    [/(^|\.)join\.com$/, "join"],
    [/(^|\.)softgarden\.io$/, "softgarden"],
    [/(^|\.)eightfold\.ai$/, "eightfold"],
    [/(^|\.)avature\.net$/, "avature"],
    [/(^|\.)csod\.com$/, "csod"],
    [/(^|\.)zwayam\.com$/, "zwayam"],
    [/(^|\.)ultipro\.com$/, "ultipro"]
  ];
  var DOM = [
    ["[data-automation-id]", "workday"],
    ['oj-input-text, oj-select-single, [class*="oj-text-field"]', "oracle"],
    ['.ph-apply-form, [data-ph-id], [class*="ph-page"]', "phenom"],
    ['[class*="iCIMS_"], iframe[src*="icims.com"]', "icims"],
    ['#resumator-application-form, [id^="resumator-"]', "jazzhr"],
    ['[class*="db-field"], [class*="db-apply"]', "darwinbox"],
    ["spl-input, spl-select, spl-dropzone", "smartrecruiters"],
    ['[data-ui="application-form"]', "workable"],
    ['form#applicationForm.form-horizontal, [class*="successfactors"]', "successfactors"]
  ];
  function detectPlatform(url, doc) {
    try {
      const host = new URL(url).hostname.toLowerCase();
      for (const [re, slug2] of HOSTS) if (re.test(host)) return slug2;
    } catch {
    }
    for (const [sel, slug2] of DOM) {
      try {
        if (doc.querySelector(sel)) return slug2;
      } catch {
      }
    }
    return "custom";
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/submit-watch.ts
  var KEY = "careeragent_pending_submit";
  var WINDOW_MS = 6e4;
  var CONFIRM_URL = /\/(thanks|thank-you|thankyou|confirmation|confirm|submitted|success|application-submitted)(\/|$|\?|#)|[?&](submitted|success)=(1|true)/i;
  var CONFIRM_TEXT = /thank(s| you) for (applying|your application|submitting)|application (has been |was )?(received|submitted|sent)|we('ve| have) received your application|successfully (submitted|applied)|your application is (complete|in)/i;
  var SUBMIT_TEXT = /^(submit( (your )?application)?|send application|complete application|apply|apply now|submit and apply)$/i;
  var SUBMIT_TEXT_NO_FORM = /^(submit( (your )?application)?|send application|complete application)$/i;
  var looksLikeApplication = (form) => !!form?.querySelector('input[type="email"], input[type="file"], textarea');
  var bodyText = (doc) => (doc.body?.innerText ?? doc.body?.textContent ?? "").slice(0, 2e5);
  function isConfirmed(p, href, text) {
    const moved = href !== p.url;
    if (moved && CONFIRM_URL.test(href)) return true;
    return CONFIRM_TEXT.test(text) && (moved || !p.textBefore);
  }
  function initSubmitWatch(getJob, onConfirmed, win = window, onAttempt) {
    const doc = win.document;
    let timer = null;
    const read = () => {
      try {
        const p = JSON.parse(win.sessionStorage.getItem(KEY) || "null");
        return p && Date.now() - p.at < WINDOW_MS ? p : null;
      } catch {
        return null;
      }
    };
    const clear = () => {
      try {
        win.sessionStorage.removeItem(KEY);
      } catch {
      }
      if (timer) clearInterval(timer);
      timer = null;
    };
    const check = () => {
      const p = read();
      if (!p) return clear();
      if (isConfirmed(p, win.location.href, bodyText(doc))) {
        clear();
        onConfirmed(p.job);
      }
    };
    const watch = () => {
      if (!timer) timer = setInterval(check, 1e3);
    };
    const arm = () => {
      try {
        onAttempt?.();
      } catch {
      }
      const job = getJob();
      if (!job) return;
      const p = { job, at: Date.now(), url: win.location.href, textBefore: CONFIRM_TEXT.test(bodyText(doc)) };
      try {
        win.sessionStorage.setItem(KEY, JSON.stringify(p));
      } catch {
      }
      watch();
    };
    doc.addEventListener("submit", (e) => {
      if (looksLikeApplication(e.target)) arm();
    }, true);
    doc.addEventListener(
      "click",
      (e) => {
        const btn = e.target?.closest?.('button, input[type="submit"], a[role="button"]');
        if (!btn) return;
        const text = (btn.textContent || btn.value || "").replace(/\s+/g, " ").trim();
        const form = btn.closest("form");
        if (form ? looksLikeApplication(form) && SUBMIT_TEXT.test(text) : SUBMIT_TEXT_NO_FORM.test(text)) arm();
      },
      true
    );
    if (read()) {
      check();
      if (read()) watch();
    }
  }

  // <stdin>
  globalThis.CareerAgentCore = { collectQuestions, readValue, pickOption, comboboxOptions, detectQuestionText, setNativeValue, detectPlatform, isConfirmed, initSubmitWatch };
})();
