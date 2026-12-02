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
      const text3 = labelledBy.split(/\s+/).map((id) => doc.getElementById(id)?.textContent?.trim() || "").join(" ").trim();
      if (text3) return text3.replace(/\s+/g, " ");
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
        const text3 = h.textContent?.trim() || "";
        if (text3.length > 1 && text3.length < 240 && (depth > 0 || text3.length > 5) && !/characters remaining|optional$|^-+ ?none ?-+$|^(select|choose)\b|^--/i.test(text3)) return text3.replace(/\s+/g, " ");
      }
    }
    const aria = control.getAttribute("aria-label");
    if (aria && aria.length > 5) return aria.trim();
    if ("placeholder" in control && control.placeholder && control.placeholder.length > 5 && !/^(start typing|type here|select|search|enter)\b/i.test(control.placeholder)) return control.placeholder.trim();
    return "";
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
  function setNativeSelect(select, matcher) {
    for (let i = 0; i < select.options.length; i++) {
      const opt = select.options[i];
      if (matcher(opt.text.toLowerCase(), opt.value.toLowerCase())) {
        select.selectedIndex = i;
        const prototype = Object.getPrototypeOf(select);
        const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
        descriptor?.set?.call(select, opt.value);
        dispatchNativeEvent(select, "input");
        dispatchNativeEvent(select, "change");
        markFilled(select);
        return true;
      }
    }
    return false;
  }
  function checkMatchingRadio(container, pattern, namePrefix) {
    const radios = Array.from(
      container.querySelectorAll('input[type="radio"]')
    );
    for (const radio of radios) {
      if (namePrefix && !radio.name.toLowerCase().includes(namePrefix.toLowerCase())) {
        continue;
      }
      const doc = radio.ownerDocument || document;
      const label = radio.closest("label") || (radio.id ? doc.querySelector(`label[for="${radio.id}"]`) : null);
      const labelText = label?.textContent?.trim() || "";
      const valText = radio.value || "";
      if (pattern.test(labelText) || pattern.test(valText)) {
        radio.checked = true;
        markFilled(radio);
        dispatchNativeEvent(radio, "click");
        dispatchNativeEvent(radio, "change");
        return true;
      }
    }
    return false;
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/geo.ts
  var COUNTRY_NAMES = {
    IN: ["India"],
    US: ["United States", "United States of America", "USA", "US"],
    GB: ["United Kingdom", "UK", "Great Britain"],
    CA: ["Canada"],
    DE: ["Germany"],
    SG: ["Singapore"],
    AU: ["Australia"],
    NL: ["Netherlands"],
    IE: ["Ireland"],
    FR: ["France"],
    AE: ["United Arab Emirates", "UAE"],
    JP: ["Japan"],
    MY: ["Malaysia"],
    ID: ["Indonesia"],
    PH: ["Philippines"],
    ES: ["Spain"],
    PL: ["Poland"],
    IL: ["Israel"],
    BR: ["Brazil"],
    MX: ["Mexico"]
  };
  var NAME_RE = [
    [/\bindia\b|\bbharat\b/i, "IN"],
    [/\bunited states\b|\bu\.s\.a?\.?(?=\s|,|$)|\bamerica\b/i, "US"],
    [/\bunited kingdom\b|\bengland\b|\bscotland\b|\bgreat britain\b|\blondon\b|\bmanchester\b/i, "GB"],
    [/\bcanada\b|\btoronto\b|\bvancouver\b|\bmontreal\b/i, "CA"],
    [/\bgermany\b|\bberlin\b|\bmunich\b|\bmünchen\b|\bhamburg\b/i, "DE"],
    [/\bsingapore\b/i, "SG"],
    [/\baustralia\b|\bsydney\b|\bmelbourne\b/i, "AU"],
    [/\bnetherlands\b|\bamsterdam\b/i, "NL"],
    [/\bireland\b|\bdublin\b/i, "IE"],
    [/\bfrance\b|\bparis\b/i, "FR"],
    [/\bunited arab emirates\b|\bdubai\b|\babu dhabi\b/i, "AE"],
    [/\bjapan\b|\btokyo\b/i, "JP"],
    [/\bmalaysia\b|\bkuala lumpur\b/i, "MY"],
    [/\bindonesia\b|\bjakarta\b/i, "ID"],
    [/\bphilippines\b|\bmanila\b/i, "PH"],
    [/\bspain\b|\bmadrid\b|\bbarcelona\b/i, "ES"],
    [/\bpoland\b|\bwarsaw\b/i, "PL"],
    [/\bisrael\b|\btel aviv\b/i, "IL"],
    [/\bbrazil\b|\bsão paulo\b|\bsao paulo\b/i, "BR"],
    [/\bmexico\b/i, "MX"],
    // Indian cities: most postings name only the city.
    [/\b(bengaluru|bangalore|mumbai|bombay|pune|hyderabad|chennai|madras|delhi|new delhi|ncr|gurgaon|gurugram|noida|kolkata|ahmedabad|jaipur|kochi|cochin|chandigarh|mohali|indore|coimbatore|trivandrum|thiruvananthapuram|mysore|mysuru|nagpur|bhubaneswar|vadodara|lucknow|visakhapatnam|surat|karnataka|maharashtra|telangana|tamil nadu|haryana|kerala)\b/i, "IN"],
    [/\b(san francisco|new york|nyc|seattle|austin|boston|chicago|los angeles|denver|atlanta|san jose|palo alto|mountain view|sunnyvale|menlo park|miami|washington,? d\.?c)\b/i, "US"]
  ];
  var CODE_RE = [
    [/\b(US|USA)\b/, "US"],
    [/\bUK\b/, "GB"],
    [/\bIND\b/, "IN"],
    [/\bUAE\b/, "AE"],
    [/,\s*(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b/, "US"]
  ];
  function countryOf(text3) {
    if (!text3) return null;
    const found = /* @__PURE__ */ new Set();
    for (const [re, c] of NAME_RE) if (re.test(text3)) found.add(c);
    for (const [re, c] of CODE_RE) if (re.test(text3)) found.add(c);
    return found.size === 1 ? [...found][0] : null;
  }
  var CITY_ALIASES = { bangalore: "bengaluru", bombay: "mumbai", madras: "chennai", gurgaon: "gurugram", calcutta: "kolkata", "new delhi": "delhi", cochin: "kochi", mysore: "mysuru" };
  var canonicalCity = (c) => {
    const k = c.toLowerCase().trim();
    return CITY_ALIASES[k] ?? k;
  };
  var cityAliases = (c) => {
    const k = canonicalCity(c);
    return [k, ...Object.entries(CITY_ALIASES).filter(([, v]) => v === k).map(([a]) => a)];
  };
  var CITY_IN_TEXT = /\b(bengaluru|bangalore|mumbai|bombay|pune|hyderabad|chennai|madras|new delhi|delhi|gurgaon|gurugram|noida|kolkata|ahmedabad|jaipur|kochi|chandigarh|mohali|indore|coimbatore|trivandrum|mysore|mysuru|san francisco|new york|seattle|austin|london|singapore|dubai|toronto|berlin|amsterdam)\b/i;
  function cityIn(text3) {
    const m = text3.match(CITY_IN_TEXT);
    return m ? canonicalCity(m[1]) : null;
  }
  function parseLocation(location) {
    const parts = location.split(",").map((s) => s.trim()).filter(Boolean);
    const code = countryOf(location);
    const lastIsCountry = parts.length > 1 && !!countryOf(parts[parts.length - 1]) && !/^[A-Z]{2}$/.test(parts[parts.length - 1]);
    const country = code ? COUNTRY_NAMES[code]?.[0] ?? "" : "";
    const rest = lastIsCountry ? parts.slice(0, -1) : parts;
    return { city: rest[0] ?? "", state: rest.length > 1 ? rest[1] : "", country, code };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/canonical.ts
  var API_KEYS = /* @__PURE__ */ new Set([
    "firstName",
    "lastName",
    "fullName",
    "email",
    "phone",
    "location",
    "city",
    "country",
    "address",
    "postalCode",
    "linkedinUrl",
    "githubUrl",
    "portfolioUrl",
    "website",
    "headline",
    "summary",
    "currentCompany",
    "currentTitle",
    "totalYoe",
    "relevantYoe",
    "skills",
    "workAuthorization",
    "requiresSponsorship",
    "willingToRelocate",
    "noticeDays",
    "servingNotice",
    "lastWorkingDay",
    "availableFrom",
    "currentCtcLpa",
    "expectedCtcLpa",
    "expectedSalary",
    "degree",
    "institution",
    "fieldOfStudy",
    "gradYear",
    "resume",
    "coverLetter"
  ]);
  var PROFILE_KEYS = /* @__PURE__ */ new Set([
    "firstName",
    "lastName",
    "fullName",
    "email",
    "phone",
    "location",
    "city",
    "country",
    "linkedinUrl",
    "githubUrl",
    "portfolioUrl",
    "website",
    "headline",
    "summary",
    "currentCompany",
    "currentTitle",
    "totalYoe",
    "skills",
    "workAuthorization",
    "requiresSponsorship",
    "noticeDays",
    "currentCtcLpa",
    "expectedCtcLpa",
    "degree",
    "institution",
    "fieldOfStudy",
    "gradYear",
    "jobStartMonth",
    "jobStartYear",
    "jobEndMonth",
    "jobEndYear",
    "jobCurrent",
    "phoneType",
    "preferredLocation",
    "saved:worked_here_before"
  ]);
  var BANK_CANONICAL = /* @__PURE__ */ new Set(["relevantYoe", "willingToRelocate", "servingNotice", "address", "postalCode", "expectedSalary", "degree", "institution", "fieldOfStudy", "gradYear"]);
  var COMPANY_SPECIFIC = /* @__PURE__ */ new Set(["saved:worked_here_before"]);
  var isEeoKey = (k) => !!k && k.startsWith("eeo:");
  var isBankKey = (k) => !!k && !COMPANY_SPECIFIC.has(k) && (isEeoKey(k) || k.startsWith("saved:") || BANK_CANONICAL.has(k));
  var isAIMappableKey = (k) => !!k && (API_KEYS.has(k) || /^saved:[a-z0-9_]+$/.test(k));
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
  var isConsentOptions = (options) => options.length > 0 && options.length <= 2 && options.some((o) => /^(i )?(agree|acknowledge|accept|confirm|consent)|acknowledged|i agree/i.test(o.trim())) || options.some((o) => /cuba|iran|north korea|crimea|sanction/i.test(o));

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
  var isEmptyQuestion = (q) => readValue(q) === "";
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
  async function pickCombobox(input, typed, a, waitMs = 300) {
    const doc = input.ownerDocument;
    const win = doc.defaultView;
    if (!win) return null;
    const setValue = (v) => {
      Object.getOwnPropertyDescriptor(win.HTMLInputElement.prototype, "value")?.set?.call(input, v);
      input.dispatchEvent(new win.Event("input", { bubbles: true }));
    };
    input.focus();
    if (input.getAttribute("aria-expanded") !== "true") {
      for (const type of ["mousedown", "mouseup", "click"]) input.dispatchEvent(new win.MouseEvent(type, { bubbles: true, cancelable: true, button: 0 }));
    }
    let opts = [];
    for (const attempt of a.alts?.length && typed ? [typed, ""] : [typed]) {
      setValue(attempt);
      for (let t = 0; t < (a.prefix ? 4 : 3) && !opts.length; t++) {
        await sleep(t ? waitMs * 2 : waitMs);
        const listId = input.getAttribute("aria-controls") || input.getAttribute("aria-owns");
        const root = input.getRootNode();
        const scope = listId && (root.getElementById(listId) || doc.getElementById(listId)) || input.closest('.select-shell, [class*="fieldEntry"], .field-wrapper, [role="group"]');
        opts = scope ? Array.from(scope.querySelectorAll('[role="option"]')) : [];
      }
      if (opts.length) break;
    }
    const i = pickOption(opts.map((o) => optText(o.textContent)), a);
    if (i < 0) {
      setValue("");
      input.blur();
      return null;
    }
    const option = opts[i];
    const text3 = optText(option.textContent);
    option.dispatchEvent(new win.MouseEvent("mousedown", { bubbles: true }));
    option.click();
    markFilled(input);
    return text3;
  }
  async function pickDropdown(el, a, waitMs = 250) {
    const doc = el.ownerDocument;
    const root = el.getRootNode();
    const before = new Set(doc.querySelectorAll('[role="listbox"]'));
    click(el);
    let opts = [];
    for (let t = 0; t < 4 && !opts.length; t++) {
      await sleep(waitMs);
      const id = el.getAttribute("aria-controls") || el.getAttribute("aria-owns");
      const own = id ? root.getElementById?.(id) ?? doc.getElementById(id) : null;
      const lists = own ? [own] : Array.from(doc.querySelectorAll('[role="listbox"]')).filter((l) => !before.has(l));
      opts = lists.flatMap((l) => Array.from(l.querySelectorAll('[role="option"]')));
    }
    const i = pickOption(opts.map((o) => optText(o.textContent)), a);
    if (i < 0) {
      el.dispatchEvent(new doc.defaultView.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
      if (opts.length) click(el);
      return null;
    }
    const text3 = optText(opts[i].textContent);
    click(opts[i]);
    markFilled(el);
    return text3;
  }
  function click(el) {
    const win = el.ownerDocument.defaultView;
    if (win) for (const type of ["mousedown", "mouseup"]) el.dispatchEvent(new win.MouseEvent(type, { bubbles: true, cancelable: true, button: 0 }));
    el.click();
  }
  function applyAnswer(q, a) {
    switch (q.kind) {
      case "text":
      case "textarea":
      case "number": {
        const v = q.kind === "number" && a.num !== void 0 ? String(a.num) : a.text;
        if (!v || q.kind === "number" && !/^-?\d+(\.\d+)?$/.test(v)) return null;
        setNativeValue(q.el, v);
        return v;
      }
      case "select": {
        const s = q.el;
        const i = pickOption(q.options, a);
        if (i < 0) return null;
        s.selectedIndex = i;
        Object.getOwnPropertyDescriptor(Object.getPrototypeOf(s), "value")?.set?.call(s, s.options[i].value);
        for (const t of ["input", "change"]) s.dispatchEvent(new s.ownerDocument.defaultView.Event(t, { bubbles: true }));
        markFilled(s);
        return q.options[i];
      }
      case "radio":
      case "checkbox": {
        const wanted = q.kind === "checkbox" && a.text.includes(" | ") ? a.text.split(" | ").map((t) => ({ ...a, text: t })) : [a];
        const picked = wanted.map((w) => pickOption(q.options, w)).filter((i) => i >= 0);
        if (!picked.length) return null;
        for (const i of picked) {
          const c = q.controls[i];
          if (!c.checked) click(c);
          if (!c.checked) c.checked = true;
          markFilled(c);
        }
        return picked.map((i) => q.options[i]).join(" | ");
      }
      case "buttons": {
        const i = pickOption(q.options, a);
        if (i < 0) return null;
        click(q.controls[i]);
        markFilled(q.controls[i]);
        return q.options[i];
      }
      case "dropdown":
        return pickDropdown(q.el, a);
      case "combobox": {
        const typed = a.exact || q.options.length ? "" : a.yes !== void 0 && a.num === void 0 ? a.yes ? "Yes" : "No" : a.num !== void 0 ? "" : a.text;
        return pickCombobox(q.el, typed, a);
      }
    }
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/report.ts
  var ATTR = "data-careeragent-filled";
  var STYLE_ID = "careeragent-autofill-style";
  var AI_ATTR = "data-careeragent-ai";
  var AI_TIP = "Mapped by AI, check";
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
  function markAIMapped(el) {
    markFilled(el);
    try {
      el.setAttribute(AI_ATTR, "1");
      if (!el.getAttribute("title")) el.setAttribute("title", AI_TIP);
    } catch {
    }
  }
  function clearMarks(doc) {
    for (const el of Array.from(doc.querySelectorAll(`[${ATTR}], [data-careeragent-attention]`))) {
      el.removeAttribute(ATTR);
      el.removeAttribute("data-careeragent-attention");
      if (el.hasAttribute(AI_ATTR)) {
        el.removeAttribute(AI_ATTR);
        if (el.getAttribute("title") === AI_TIP) el.removeAttribute("title");
      }
    }
  }
  function groupLabel(el) {
    const ids = el.closest('[role="group"][aria-labelledby]')?.getAttribute("aria-labelledby") || "";
    return ids.split(/\s+/).map((id) => el.ownerDocument.getElementById(id)?.textContent || "").join(" ").replace(/\s+/g, " ").trim();
  }
  var isFile = (el) => el instanceof HTMLInputElement && el.type === "file";
  var comboValue = (el) => el.closest('[class*="control"]')?.querySelector('[class*="singleValue"], [class*="single-value"], [class*="multiValue"]')?.textContent?.trim() || "";
  function labelFor(el) {
    if (isFile(el) && groupLabel(el)) return groupLabel(el).slice(0, 80);
    if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement || el.matches(DROPDOWN)) {
      const q = detectQuestionText(el);
      if (q) return q;
    }
    const id = el.getAttribute("id");
    const doc = el.ownerDocument;
    const byFor = id ? doc.querySelector(`label[for="${CSS_escape(id)}"]`) : null;
    const text3 = (byFor?.textContent || el.closest("label")?.textContent || el.getAttribute("aria-label") || el.getAttribute("name") || el.getAttribute("placeholder") || "").replace(/\s+/g, " ").trim();
    return text3.slice(0, 80) || (el instanceof HTMLInputElement && el.type === "file" ? "File upload" : el.tagName.toLowerCase());
  }
  function choiceText(el) {
    if (el.type === "checkbox" && !el.checked) return "unchecked";
    const text3 = (el.labels?.[0]?.textContent || el.getAttribute("aria-label") || "").replace(/\s+/g, " ").trim();
    return text3 || (el.value && el.value !== "on" ? el.value : "selected");
  }
  function CSS_escape(s) {
    return s.replace(/["\\]/g, "\\$&");
  }
  function isVisible(el) {
    const he = el;
    if (he.hidden || he.getAttribute("aria-hidden") === "true") return false;
    const view = el.ownerDocument.defaultView;
    if (!view) return true;
    const cs = view.getComputedStyle(he);
    return cs.display !== "none" && cs.visibility !== "hidden";
  }
  function isEmpty(el) {
    if (el instanceof HTMLInputElement) {
      if (el.type === "checkbox" || el.type === "radio") {
        const name = el.name;
        const group = name ? Array.from(el.ownerDocument.querySelectorAll(`input[type="${el.type}"][name="${CSS_escape(name)}"]`)) : [el];
        return !group.some((g) => g.checked);
      }
      if (el.type === "file") return !el.files || el.files.length === 0;
      if (el.getAttribute("role") === "combobox") return !comboValue(el);
      return el.value.trim() === "";
    }
    if (el instanceof HTMLTextAreaElement) return el.value.trim() === "";
    if (el instanceof HTMLSelectElement) return el.value === "" || el.selectedIndex < 0;
    if (el.matches(DROPDOWN)) return !dropdownValue(el);
    return false;
  }
  function buildFillReport(doc) {
    const filled = [];
    for (const el of Array.from(doc.querySelectorAll(`[${ATTR}]`))) {
      const value = isFile(el) ? el.files?.[0]?.name || "file" : el.getAttribute("role") === "combobox" ? comboValue(el) : el instanceof HTMLSelectElement ? Array.from(el.selectedOptions, (o) => o.textContent?.replace(/\s+/g, " ").trim()).filter(Boolean).join(", ") : el instanceof HTMLInputElement && (el.type === "radio" || el.type === "checkbox") ? choiceText(el) : el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement ? el.value : (el.textContent || "").replace(/\s+/g, " ").trim();
      filled.push({ label: labelFor(el), value: String(value).slice(0, 120) });
    }
    const seen = /* @__PURE__ */ new Set();
    const empty = [];
    const candidates = Array.from(doc.querySelectorAll(`input:not([type="hidden"]):not([type="submit"]):not([type="button"]), textarea, select, ${DROPDOWN}`));
    for (const el of candidates) {
      const required = el.hasAttribute("required") || el.getAttribute("aria-required") === "true" || isFile(el) && !!el.closest('[aria-required="true"]');
      if (!required || el.disabled || el.readOnly || el.closest('[aria-disabled="true"]') || !isVisible(el) || !isEmpty(el) || el.hasAttribute(ATTR)) continue;
      const label = labelFor(el);
      const key = `${el.name || ""}|${label}`;
      if (seen.has(key)) continue;
      seen.add(key);
      empty.push(label);
      try {
        el.setAttribute("data-careeragent-attention", "1");
      } catch {
      }
    }
    return { filled, empty };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/answers.ts
  function normalizeQuestion(q) {
    return q.toLowerCase().replace(/\(\s*(optional|required)\s*\)|\*+/g, " ").replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim().replace(/ (optional|required)$/, "").slice(0, 200);
  }
  var bankRecordKey = (key) => `key:${key}`;
  function findByKey(answers, key) {
    return key && isBankKey(key) && answers[bankRecordKey(key)] || null;
  }
  function findByLabel(answers, question) {
    const n = normalizeQuestion(question);
    if (!n) return null;
    if (answers[n]) return answers[n];
    return Object.entries(answers).find(([k, a]) => !k.startsWith("key:") && normalizeQuestion(a.question) === n)?.[1] ?? null;
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/extras.ts
  var RESUME_HINT = /resume|résumé|\bcv\b|curriculum/i;
  async function resumeBytes(win, r) {
    if ("blob" in r && r.blob) return r.blob;
    if ("data" in r && r.data) return Uint8Array.from(win.atob(r.data), (c) => c.charCodeAt(0));
    if ("url" in r && r.url) {
      const res = await fetch(r.url, { credentials: "omit" });
      return res.ok ? await res.blob() : null;
    }
    return null;
  }
  async function attachResume(doc, resume) {
    if (!resume || !("data" in resume && resume.data || "blob" in resume && resume.blob || "url" in resume && resume.url)) return false;
    const inputs = deepQueryAll(doc, 'input[type="file"]').filter((i) => !i.disabled);
    if (inputs.length === 0) return false;
    const describe2 = (i) => [i.name, i.id, i.accept, i.getAttribute("aria-label"), i.getAttribute("data-automation-id"), detectQuestionText(i), i.closest("label")?.textContent, i.parentElement?.textContent?.slice(0, 200)].filter(Boolean).join(" ");
    const parser = (i) => /autofill|parse|import/i.test(`${i.closest('[class*="autofill" i], [class*="parse" i]') ? "autofill" : ""} ${i.parentElement?.textContent?.slice(0, 200) ?? ""}`);
    const own = (i) => RESUME_HINT.test(`${i.name} ${i.id} ${detectQuestionText(i)}`);
    const target = inputs.find((i) => own(i) && !parser(i)) ?? inputs.find((i) => RESUME_HINT.test(describe2(i)) && !parser(i)) ?? inputs.find((i) => RESUME_HINT.test(describe2(i))) ?? (inputs.length === 1 && /pdf|\*|^$/.test(inputs[0].accept) ? inputs[0] : null);
    if (!target || target.files && target.files.length > 0) return false;
    try {
      const win = doc.defaultView;
      if (!win || typeof win.DataTransfer !== "function") return false;
      const bytes = await resumeBytes(win, resume);
      if (!bytes) return false;
      const file = new win.File([bytes], resume.name, { type: resume.type || "application/pdf" });
      const dt = new win.DataTransfer();
      dt.items.add(file);
      target.files = dt.files;
      target.dispatchEvent(new win.Event("input", { bubbles: true }));
      target.dispatchEvent(new win.Event("change", { bubbles: true }));
      markFilled(target);
      return true;
    } catch {
      return false;
    }
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/extractors/greenhouse.ts
  function isGreenhousePage(url, doc = document) {
    return url.includes("boards.greenhouse.io") || url.includes("gh_jid=") || !!doc.querySelector("#app_body, #grnhse_app, .app-title");
  }
  function extractGreenhouse(url, doc = document) {
    if (!isGreenhousePage(url, doc)) return null;
    const titleEl = doc.querySelector(".app-title") || doc.querySelector("#header h1") || doc.querySelector("h1") || doc.querySelector('[data-qa="job-title"]');
    const title = titleEl?.textContent?.trim() || "Job Opportunity";
    let company = "";
    const companyEl = doc.querySelector(".company-name") || doc.querySelector("#header .company-name") || doc.querySelector(".company");
    if (companyEl?.textContent?.trim()) {
      company = companyEl.textContent.trim().replace(/^at\s+/i, "");
    } else {
      try {
        const parsed = new URL(url);
        const parts = parsed.pathname.split("/").filter(Boolean);
        const forParam = parsed.searchParams.get("for");
        if (forParam) {
          company = forParam.charAt(0).toUpperCase() + forParam.slice(1);
        } else if (parts[0] && parts[0] !== "embed") {
          company = parts[0].charAt(0).toUpperCase() + parts[0].slice(1);
        } else if (parts[1]) {
          company = parts[1].charAt(0).toUpperCase() + parts[1].slice(1);
        }
      } catch {
        company = "Greenhouse Employer";
      }
    }
    const locationEl = doc.querySelector(".location") || doc.querySelector("#header .location") || doc.querySelector(".body--metadata");
    const location = locationEl?.textContent?.trim() || "Remote / Unspecified";
    return {
      title,
      company: company || "Company",
      location,
      url: doc.querySelector('link[rel="canonical"]')?.href || url,
      atsType: "greenhouse"
    };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/extractors/lever.ts
  function isLeverPage(url, doc = document) {
    return url.includes("jobs.lever.co") || !!doc.querySelector(".posting-headline, .lever-job-details");
  }
  function extractLever(url, doc = document) {
    if (!isLeverPage(url, doc)) return null;
    const titleEl = doc.querySelector(".posting-headline h2") || doc.querySelector(".posting-headline") || doc.querySelector("h2") || doc.querySelector("h1");
    const title = titleEl?.textContent?.trim() || "Job Opportunity";
    let company = "";
    const logoEl = doc.querySelector(".main-header-logo img");
    if (logoEl && logoEl.alt) {
      company = logoEl.alt.replace(/ logo/i, "").trim();
    }
    if (!company) {
      try {
        const parsed = new URL(url);
        const parts = parsed.pathname.split("/").filter(Boolean);
        if (parts[0]) {
          company = parts[0].charAt(0).toUpperCase() + parts[0].slice(1);
        }
      } catch {
        company = "Lever Employer";
      }
    }
    const locationEl = doc.querySelector(".posting-categories .location") || doc.querySelector(".posting-categories .workplaceTypes") || doc.querySelector(".posting-categories");
    const location = locationEl?.textContent?.trim() || "Remote / Unspecified";
    return {
      title,
      company: company || "Company",
      location,
      url: doc.querySelector('link[rel="canonical"]')?.href || url,
      atsType: "lever"
    };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/extractors/ashby.ts
  function isAshbyPage(url, doc = document) {
    return url.includes("jobs.ashbyhq.com") || !!doc.querySelector('[data-qa="job-title"], [data-ashby-job-title], div[class*="JobPosting_title"]');
  }
  function extractAshby(url, doc = document) {
    if (!isAshbyPage(url, doc)) return null;
    const titleEl = doc.querySelector('[data-qa="job-title"]') || doc.querySelector("[data-ashby-job-title]") || doc.querySelector('div[class*="JobPosting_title"]') || doc.querySelector("h1");
    const title = titleEl?.textContent?.trim() || "Job Opportunity";
    let company = "";
    const logoEl = doc.querySelector('header img[alt], [data-qa="company-logo"]');
    if (logoEl && logoEl.alt) {
      company = logoEl.alt.replace(/ logo/i, "").trim();
    }
    if (!company) {
      try {
        const parsed = new URL(url);
        const parts = parsed.pathname.split("/").filter(Boolean);
        if (parts[0]) {
          company = decodeURIComponent(parts[0]).charAt(0).toUpperCase() + decodeURIComponent(parts[0]).slice(1);
        }
      } catch {
        company = "Ashby Employer";
      }
    }
    const locationEl = doc.querySelector('[data-qa="job-location"]') || doc.querySelector('div[class*="JobPosting_location"]') || doc.querySelector('header span[class*="location"]');
    const location = locationEl?.textContent?.trim() || "Remote / Unspecified";
    return {
      title,
      company: company || "Company",
      location,
      url: doc.querySelector('link[rel="canonical"]')?.href || url,
      atsType: "ashby"
    };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/jobboards.ts
  function jobKey(href) {
    let u;
    try {
      u = new URL(href);
    } catch {
      return null;
    }
    if (/(^|\.)linkedin\.com$/.test(u.hostname)) {
      const id = u.searchParams.get("currentJobId") || (u.pathname.match(/^\/jobs\/view\/(?:[^/]*-)?(\d+)\/?$/) || [])[1];
      return id && /^\d+$/.test(id) ? { id: `linkedin:${id}`, url: `https://www.linkedin.com/jobs/view/${id}/` } : null;
    }
    if (/(^|\.)naukri\.com$/.test(u.hostname)) {
      const id = (u.pathname.match(/^\/job-listings-[^/]*?-(\d{6,})\/?$/) || [])[1];
      return id ? { id: `naukri:${id}`, url: `https://www.naukri.com${u.pathname.replace(/\/$/, "")}` } : null;
    }
    return null;
  }
  var SITES = {
    linkedin: {
      name: "linkedin",
      title: [".job-details-jobs-unified-top-card__job-title h1", ".job-details-jobs-unified-top-card__job-title", ".jobs-unified-top-card__job-title", ".top-card-layout__title", "h1"],
      company: [".job-details-jobs-unified-top-card__company-name a", ".job-details-jobs-unified-top-card__company-name", ".jobs-unified-top-card__company-name a", ".jobs-unified-top-card__company-name", ".topcard__org-name-link"],
      description: [".jobs-description__content", ".jobs-description-content__text", "#job-details", ".jobs-description", ".description__text"]
    },
    naukri: {
      name: "naukri",
      title: ['[class*="jd-header-title"]', "h1"],
      company: ['[class*="jd-header-comp-name"] a', '[class*="jd-header-comp-name"]'],
      description: ['[class*="job-desc-container"]', '[class*="dang-inner-html"]', ".job-desc"]
    }
  };
  var siteFor = (hostname) => hostname.endsWith("naukri.com") ? SITES.naukri : SITES.linkedin;
  var text = (el) => (el?.innerText ?? el?.textContent ?? "").trim();
  function firstText(doc, selectors) {
    for (const sel of selectors) {
      const t = text(doc.querySelector(sel));
      if (t) return t;
    }
    return "";
  }
  function aboutTheJob(doc) {
    const h = [...doc.querySelectorAll("h1,h2,h3,h4,p,span")].find((e) => /^about the job$/i.test(text(e)));
    for (let el = h?.parentElement ?? null, i = 0; el && i < 5; el = el.parentElement, i++) {
      const t = text(el).replace(/^about the job\s*/i, "");
      if (t.length > 300) return t;
    }
    return "";
  }
  function readBoardJob(href, doc) {
    const key = jobKey(href);
    if (!key) return null;
    const site = siteFor(new URL(href).hostname);
    const description = (firstText(doc, site.description) || aboutTheJob(doc)).slice(0, 2e4);
    if (!description) return null;
    const [tTitle, tCompany] = doc.title.split(" | ");
    return { ...key, title: (firstText(doc, site.title) || tTitle || "").slice(0, 300), company: (firstText(doc, site.company).split("\n")[0].trim() || (tCompany && tCompany !== "LinkedIn" ? tCompany : "")).slice(0, 200), page_title: doc.title.slice(0, 300), description };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/extractors/linkedin.ts
  function isLinkedInJobsPage(url) {
    return url.includes("linkedin.com/jobs");
  }
  function extractLinkedIn(url, doc = document) {
    if (!isLinkedInJobsPage(url)) return null;
    const board = readBoardJob(url, doc);
    if (board?.title && board.company) {
      const loc = doc.querySelector(".job-details-jobs-unified-top-card__bullet, .jobs-unified-top-card__bullet, .topcard__flavor--bullet");
      return { title: board.title, company: board.company, location: loc?.textContent?.trim() ?? "", url: board.url, atsType: "linkedin", description: board.description };
    }
    const titleEl = doc.querySelector(".job-details-jobs-unified-top-card__job-title") || doc.querySelector(".jobs-unified-top-card__job-title") || doc.querySelector(".top-card-layout__title") || doc.querySelector("h1.t-24") || doc.querySelector("h1");
    if (!titleEl) return null;
    const title = titleEl.textContent?.trim() || "LinkedIn Job";
    const companyEl = doc.querySelector(".job-details-jobs-unified-top-card__company-name a") || doc.querySelector(".job-details-jobs-unified-top-card__company-name") || doc.querySelector(".jobs-unified-top-card__company-name") || doc.querySelector(".topcard__org-name-link") || doc.querySelector("a.topcard__org-name-link");
    const company = companyEl?.textContent?.trim() || "LinkedIn Recruiter";
    const locationEl = doc.querySelector(".job-details-jobs-unified-top-card__bullet") || doc.querySelector(".jobs-unified-top-card__bullet") || doc.querySelector(".topcard__flavor--bullet") || doc.querySelector(".job-details-jobs-unified-top-card__workplace-type");
    const location = locationEl?.textContent?.trim() || "Location via LinkedIn";
    return {
      title,
      company,
      location,
      url: doc.querySelector('link[rel="canonical"]')?.href || url,
      atsType: "linkedin"
    };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/extractors/generic.ts
  function extractGeneric(url, doc = document) {
    let title = "";
    let company = "";
    let location = "";
    let hasJobPostingSchema = false;
    try {
      const jsonLdScripts = doc.querySelectorAll('script[type="application/ld+json"]');
      for (const script of Array.from(jsonLdScripts)) {
        try {
          const data = JSON.parse(script.textContent || "{}");
          const items = Array.isArray(data) ? data : data["@graph"] ? data["@graph"] : [data];
          for (const item of items) {
            if (item["@type"] === "JobPosting") {
              hasJobPostingSchema = true;
              title = item.title || item.name || "";
              if (typeof item.hiringOrganization === "string") {
                company = item.hiringOrganization;
              } else if (item.hiringOrganization?.name) {
                company = item.hiringOrganization.name;
              }
              if (item.jobLocation?.address) {
                const addr = item.jobLocation.address;
                location = [addr.addressLocality, addr.addressRegion, addr.addressCountry].filter(Boolean).join(", ");
              }
              break;
            }
          }
        } catch {
        }
        if (title && company) break;
      }
    } catch {
    }
    const isJobBoard = /indeed\.com|glassdoor\.com|wellfound\.com|builtin\.com|naukri\.com|ziprecruiter\.com|dice\.com/i.test(url);
    const hasJobPath = /\/(job|jobs|careers|positions|openings|roles|apply)\b/i.test(url);
    if (!hasJobPostingSchema && !isJobBoard && !hasJobPath) {
      return null;
    }
    if (!title) {
      const ogTitle = doc.querySelector('meta[property="og:title"]')?.getAttribute("content");
      if (ogTitle) {
        const parts = ogTitle.split(/ at | - | \| /i);
        title = parts[0]?.trim() || "";
        if (!company && parts[1]) {
          company = parts[1]?.trim() || "";
        }
      }
    }
    if (!title) {
      const h1 = doc.querySelector("h1");
      if (h1?.textContent?.trim()) {
        title = h1.textContent.trim();
      } else {
        title = doc.title ? doc.title.split(/ - | \| /)[0].trim() : "Position";
      }
    }
    if (!company) {
      const siteName = doc.querySelector('meta[property="og:site_name"]')?.getAttribute("content");
      if (siteName) {
        company = siteName.trim();
      } else {
        try {
          const parsed = new URL(url);
          const hostParts = parsed.hostname.replace(/^www\./, "").split(".");
          company = hostParts[0].charAt(0).toUpperCase() + hostParts[0].slice(1);
        } catch {
          company = "Company";
        }
      }
    }
    if (!location) {
      const locMeta = doc.querySelector('meta[name="geo.placename"]')?.getAttribute("content");
      location = locMeta || "Remote / Listed in Job Details";
    }
    const atsType = url.includes("indeed.com") ? "indeed" : url.includes("linkedin.com") ? "linkedin" : "generic";
    return {
      title,
      company,
      location,
      url: doc.querySelector('link[rel="canonical"]')?.href || url,
      atsType
    };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/extractors/index.ts
  function extractJobDetails(url, doc = document) {
    if (isGreenhousePage(url, doc)) {
      const gh = extractGreenhouse(url, doc);
      if (gh) return gh;
    }
    if (isLeverPage(url, doc)) {
      const lever = extractLever(url, doc);
      if (lever) return lever;
    }
    if (isAshbyPage(url, doc)) {
      const ashby = extractAshby(url, doc);
      if (ashby) return ashby;
    }
    if (isLinkedInJobsPage(url)) {
      const li = extractLinkedIn(url, doc);
      if (li) return li;
    }
    return extractGeneric(url, doc);
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/profile-fields.ts
  var AUTHORIZED = /* @__PURE__ */ new Set(["US_CITIZEN", "GREEN_CARD", "PERMANENT_RESIDENT"]);
  var WITHOUT_SPONSORSHIP = /without (the need for |needing |requiring )?(any |a )?(visa |employer |company )?sponsor/i;
  function workAuthAnswer(label, p, jobCountry) {
    const key = canonicalKey(label);
    if (key !== "workAuthorization" && key !== "requiresSponsorship") return null;
    let authorized;
    let sponsorship;
    const byCountry = p.workAuthByCountry && Object.keys(p.workAuthByCountry).length ? p.workAuthByCountry : null;
    if (byCountry) {
      const country = countryOf(label) ?? jobCountry ?? null;
      const status = country ? byCountry[country] : void 0;
      if (!status) return null;
      sponsorship = status === "needs_sponsorship";
      authorized = !sponsorship;
    } else if (p.workAuthorization === "INDIAN_CITIZEN" || p.workAuthorization === "NEED_VISA_ABROAD") {
      const country = countryOf(label) ?? jobCountry ?? null;
      if (!country) return null;
      if (country !== "IN" && !p.requiresSponsorship && p.workAuthorization === "INDIAN_CITIZEN") return null;
      sponsorship = country !== "IN";
      authorized = country === "IN";
      if (key === "workAuthorization" && !authorized && !WITHOUT_SPONSORSHIP.test(label)) return { field: "Work Authorized", yes: false };
    } else {
      if (!p.workAuthorization) return null;
      sponsorship = p.requiresSponsorship || p.workAuthorization === "NEED_SPONSORSHIP";
      authorized = AUTHORIZED.has(p.workAuthorization);
    }
    if (WITHOUT_SPONSORSHIP.test(label)) return sponsorship ? { field: "Work Authorized", yes: false } : authorized ? { field: "Work Authorized", yes: true } : null;
    if (key === "workAuthorization") return authorized ? { field: "Work Authorized", yes: true } : null;
    return { field: "Requires Sponsorship", yes: sponsorship };
  }
  function chooseYesNo(field, yes) {
    const re = yes ? /^\s*yes\b/i : /^\s*no\b/i;
    const select = field.querySelector("select");
    if (select && setNativeSelect(select, (t, v) => re.test(t) || re.test(v))) return true;
    if (checkMatchingRadio(field, re)) return true;
    const button = Array.from(field.querySelectorAll("button")).find((b) => re.test(b.textContent || "") && /^\s*(yes|no)\s*$/i.test(b.textContent || ""));
    if (!button) return false;
    button.click();
    markFilled(button);
    return true;
  }
  function fillWorkAuth(field, label, p, jobCountry) {
    const a = workAuthAnswer(label, p, jobCountry);
    return a && chooseYesNo(field, a.yes) ? a : null;
  }
  var num = (s) => {
    const n = Number(String(s ?? "").replace(/,/g, "").trim());
    return String(s ?? "").trim() && Number.isFinite(n) ? n : null;
  };
  var fmt = (n) => String(Math.round(n * 100) / 100);
  var esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  function degreeAlts(degree) {
    const d = (degree ?? "").toLowerCase();
    if (/^(b\.?\s?(tech|e|sc|com|a|ca|ba|arch|des)\b|bachelor|undergrad|be\b)/.test(d)) return ["bachelor's degree", "bachelors degree", "bachelor", "graduate", "bachelor of technology", "bachelor of engineering", "b.e./b.tech", "undergraduate"];
    if (/^(m\.?\s?(tech|e|sc|com|a|ca|ba|s|des)\b|mba|pgdm|master|post ?grad)/.test(d)) return ["master's degree", "masters degree", "master", "post graduate", "postgraduate", "master of technology", "m.e./m.tech"];
    if (/^(ph\.?d|doctor)/.test(d)) return ["doctorate", "phd", "ph.d"];
    if (/diploma/.test(d)) return ["diploma"];
    return [];
  }
  var currentJob = (p) => p.experiences?.find((e) => e.current) ?? p.experiences?.find((e) => !e.endDate?.trim() || /present|current|now|ongoing/i.test(e.endDate)) ?? null;
  var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  function parseYearMonth(s) {
    const t = (s ?? "").trim();
    const y = t.match(/\b(19|20)\d{2}\b/);
    if (!y) return null;
    const name = MONTHS.findIndex((m) => new RegExp(`\\b${m.slice(0, 3)}`, "i").test(t));
    const num2 = t.match(/\b(19|20)\d{2}[-/.](\d{1,2})\b/)?.[2] ?? t.match(/\b(\d{1,2})[-/.](19|20)\d{2}\b/)?.[1];
    const month = name >= 0 ? name + 1 : num2 && +num2 >= 1 && +num2 <= 12 ? +num2 : void 0;
    return { year: +y[0], month };
  }
  function profileAnswer(key, label, p, ctx = {}, kind = "text") {
    const l = label.toLowerCase();
    const text3 = (field, v, extra = {}) => v && v.trim() ? { field, text: v.trim(), ...extra } : null;
    const loc = parseLocation(p.location || "");
    const typeahead = kind === "combobox";
    const money = (lpa, field) => {
      if (lpa === null) return null;
      if (/lpa|lakh|lac\b|lacs|\bl\)/.test(l)) return { field, text: fmt(lpa), num: lpa };
      if (/\binr\b|₹|rupees|in rs\b|per annum|annual|p\.a\./.test(l)) return { field, text: String(Math.round(lpa * 1e5)), num: lpa };
      return { field, text: kind === "number" ? fmt(lpa) : `${fmt(lpa)} LPA`, num: lpa };
    };
    const edu = p.education?.[0];
    switch (key) {
      case "firstName":
        return text3(/preferred|nick|known as|go by/.test(l) ? "Preferred name" : "First name", p.firstName);
      case "lastName":
        return text3("Last name", p.lastName);
      case "fullName":
        return text3("Full name", `${p.firstName ?? ""} ${p.lastName ?? ""}`);
      case "email":
        return text3("Email", p.email);
      case "phone":
        return text3("Phone", p.phone);
      case "linkedinUrl":
        return text3("LinkedIn", p.linkedinUrl);
      case "githubUrl":
        return text3("GitHub", p.githubUrl);
      case "portfolioUrl":
      case "website":
        return text3("Portfolio", p.portfolioUrl);
      case "headline":
        return text3("Headline", p.headline);
      case "summary":
        return text3("Summary", p.summary);
      case "skills":
        return text3("Skills", p.skills?.join(", "));
      case "degree":
        return text3("Degree", edu?.degree, { alts: degreeAlts(edu?.degree) });
      case "phoneType":
        return { field: "Phone type", text: "Mobile", alts: ["Cell", "Cellular", "Personal"] };
      // The first city the profile prefers, else where the candidate lives.
      case "preferredLocation": {
        const city = p.preferredLocations?.[0]?.split(",")[0].trim() || loc.city;
        return text3("Preferred location", city, { alts: cityAliases(city), prefix: typeahead });
      }
      case "institution":
        return text3("Institution", edu?.institution);
      case "fieldOfStudy":
        return text3("Field of study", edu?.fieldOfStudy);
      case "gradYear":
        return text3("Graduation year", edu?.graduationYear);
      // Location in the shape the label asks for; a typeahead gets the city typed and the first option starting with it.
      case "city":
      case "location":
        if (typeahead || key === "city") return text3("City", loc.city, { alts: cityAliases(loc.city), prefix: typeahead });
        if (/city and state|city, state|city\/state/.test(l)) return text3("City and state", loc.state ? `${loc.city}, ${loc.state}` : null);
        if (/^\s*(state|province)\b|state\/province|state of residence/.test(l)) return text3("State", loc.state);
        return text3("Location", p.location);
      case "country":
        if (/anticipate|plan to work|intend to work|expect to work/.test(l)) return ctx.jobCountry ? text3("Country", COUNTRY_NAMES[ctx.jobCountry]?.[0], { alts: COUNTRY_NAMES[ctx.jobCountry] }) : null;
        return text3("Country", loc.country, { alts: loc.code ? COUNTRY_NAMES[loc.code] : [] });
      case "currentCompany":
        return text3("Current company", p.currentCompany || currentJob(p)?.company);
      case "currentTitle":
        return text3("Current title", currentJob(p)?.role, p.experiences?.length ? { alts: ["Experienced Professional"] } : {});
      // A lone "Current role" checkbox: ticked only while the job has no end date (its option text is the label itself).
      case "jobCurrent": {
        if (kind !== "checkbox") return text3("Current title", currentJob(p)?.role);
        const job = currentJob(p);
        return job && (job.current || !job.endDate?.trim() || /present|current|now|ongoing/i.test(job.endDate)) ? { field: "Current role", text: label.trim() } : null;
      }
      case "jobStartMonth":
      case "jobEndMonth":
      case "jobStartYear":
      case "jobEndYear": {
        const job = currentJob(p);
        const d = parseYearMonth(key.startsWith("jobStart") ? job?.startDate : job?.current ? "" : job?.endDate);
        if (!d) return null;
        const label2 = key.startsWith("jobStart") ? "Job start" : "Job end";
        if (key.endsWith("Year")) return { field: `${label2} year`, text: String(d.year), num: d.year };
        if (!d.month) return null;
        const name = MONTHS[d.month - 1];
        return { field: `${label2} month`, text: name, num: d.month, alts: [name.slice(0, 3), String(d.month).padStart(2, "0"), String(d.month)] };
      }
      case "expectedCtcLpa":
        return money(num(p.expectedCtcLpa), "Expected CTC");
      case "currentCtcLpa":
        return money(num(p.currentCtcLpa), "Current CTC");
      case "noticeDays": {
        const days = num(p.noticeDays);
        if (days === null) return null;
        if (/immediate/.test(l)) return { field: "Available immediately", text: days === 0 ? "Yes" : "No", yes: days === 0 };
        if (/month/.test(l)) return { field: "Notice period", text: fmt(days / 30), num: days / 30 };
        return { field: "Notice period", text: kind === "number" || /days/.test(l) ? fmt(days) : `${fmt(days)} days`, num: days };
      }
      case "totalYoe": {
        const yoe = num(p.totalYoe);
        if (yoe === null) return null;
        return /month/.test(l) ? { field: "Total experience", text: fmt(Math.round(yoe * 12)), num: Math.round(yoe * 12) } : { field: "Total experience", text: fmt(yoe), num: yoe };
      }
      case "workAuthorization":
      case "requiresSponsorship": {
        const wa = workAuthAnswer(label, p, ctx.jobCountry);
        return wa ? { field: wa.field, text: wa.yes ? "Yes" : "No", yes: wa.yes } : null;
      }
      case "saved:worked_here_before": {
        const company = (ctx.company || "").trim();
        if (!company) return null;
        const first = company.split(/\s+/)[0].toLowerCase();
        const names = new RegExp(`\\b${esc(first)}`, "i").test(label) || /this (company|organi[sz]ation|firm)|\bus\b|our (company|organi[sz]ation)/i.test(label);
        if (!names) return null;
        const past = [p.currentCompany, ...(p.experiences ?? []).map((e) => e.company)].filter((c) => !!c?.trim());
        const worked = past.some((c) => c.toLowerCase().includes(first) || company.toLowerCase().includes(c.toLowerCase().split(/\s+/)[0]));
        return worked ? null : { field: "Worked here before", text: "No", yes: false };
      }
    }
    return null;
  }
  function bankAnswer(saved, key) {
    const t = saved.answer.trim();
    const yn = t.match(/^(yes|no)\b/i);
    const n = t.match(/^\s*(\d+(?:\.\d+)?)\s*(years?|yrs?|days?|months?|lpa|l|lakhs?)?\s*$/i);
    return { text: t, yes: yn ? yn[1].toLowerCase() === "yes" : void 0, num: n ? +n[1] : void 0, exact: isEeoKey(key) };
  }
  function answerFor(q, key, p, ctx) {
    if (key === "consent" || isConsentOptions(q.options)) return null;
    if (key && PROFILE_KEYS.has(key)) {
      const a = profileAnswer(key, q.label, p, ctx, q.kind);
      if (a) return { a, field: a.field, source: "profile" };
    }
    const answers = ctx.answers;
    if (!answers) return null;
    const byKey = findByKey(answers, key);
    if (byKey) return { a: bankAnswer(byKey, key), field: q.label.slice(0, 60), source: "bank" };
    if (isEeoKey(key)) return null;
    const byLabel = findByLabel(answers, q.label);
    return byLabel ? { a: bankAnswer(byLabel, null), field: q.label.slice(0, 60), source: "bank" } : null;
  }
  async function fillQuestions(doc, p, ctx = {}, kinds) {
    const filled = [];
    const unmapped = [];
    for (const q of collectQuestions(doc)) {
      if (kinds && !kinds.includes(q.kind) || !q.label || !isEmptyQuestion(q)) continue;
      const key = canonicalKey(q.label);
      const hit = answerFor(q, key, p, ctx);
      if (hit) {
        const set = applyAnswer(q, hit.a);
        const value = set instanceof Promise ? await set : set;
        if (value) {
          filled.push({ question: q, key, field: hit.field, value, source: hit.source });
          continue;
        }
      }
      if (!key && q.kind !== "textarea" && !isConsentOptions(q.options)) unmapped.push(q);
    }
    return { filled, unmapped };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/greenhouse.ts
  function autofillGreenhouse(profile, doc = document, jobCountry) {
    let fieldsFilled = 0;
    const details = {};
    const firstNameInput = doc.querySelector(
      '#first_name, input[name="job_application[first_name]"], input[autocomplete="given-name"]'
    );
    if (firstNameInput && profile.firstName) {
      setNativeValue(firstNameInput, profile.firstName);
      fieldsFilled++;
      details["First Name"] = profile.firstName;
    }
    const lastNameInput = doc.querySelector(
      '#last_name, input[name="job_application[last_name]"], input[autocomplete="family-name"]'
    );
    if (lastNameInput && profile.lastName) {
      setNativeValue(lastNameInput, profile.lastName);
      fieldsFilled++;
      details["Last Name"] = profile.lastName;
    }
    const emailInput = doc.querySelector(
      '#email, input[name="job_application[email]"], input[type="email"]'
    );
    if (emailInput && profile.email) {
      setNativeValue(emailInput, profile.email);
      fieldsFilled++;
      details["Email"] = profile.email;
    }
    const phoneInput = doc.querySelector(
      '#phone, input[name="job_application[phone]"], input[type="tel"]'
    );
    if (phoneInput && profile.phone) {
      setNativeValue(phoneInput, profile.phone);
      fieldsFilled++;
      details["Phone"] = profile.phone;
    }
    const locationInput = doc.querySelector(
      '#job_application_location, input[name="job_application[location]"]'
    );
    if (locationInput && profile.location) {
      setNativeValue(locationInput, profile.location);
      fieldsFilled++;
      details["Location"] = profile.location;
    }
    const allFieldDivs = doc.querySelectorAll('.field, .custom-question, [class*="field-"]');
    allFieldDivs.forEach((field) => {
      const label = field.querySelector("label")?.textContent || "";
      const textInput = field.querySelector('input[type="text"], input[type="url"]');
      if (textInput) {
        if (/linkedin/i.test(label) && profile.linkedinUrl && !textInput.value) {
          setNativeValue(textInput, profile.linkedinUrl);
          fieldsFilled++;
          details["LinkedIn"] = profile.linkedinUrl;
        } else if (/github/i.test(label) && profile.githubUrl && !textInput.value) {
          setNativeValue(textInput, profile.githubUrl);
          fieldsFilled++;
          details["GitHub"] = profile.githubUrl;
        } else if (/(website|portfolio|personal url)/i.test(label) && profile.portfolioUrl && !textInput.value) {
          setNativeValue(textInput, profile.portfolioUrl);
          fieldsFilled++;
          details["Portfolio"] = profile.portfolioUrl;
        }
      }
      const wa = fillWorkAuth(field, label, profile, jobCountry);
      if (wa) {
        fieldsFilled++;
        details[wa.field] = wa.yes ? "Yes" : "No";
      }
    });
    return {
      success: fieldsFilled > 0,
      fieldsFilled,
      atsType: "greenhouse",
      message: fieldsFilled > 0 ? `Autofilled ${fieldsFilled} fields in Greenhouse application!` : "No compatible Greenhouse form fields found on this page.",
      details
    };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/lever.ts
  function autofillLever(profile, doc = document, jobCountry) {
    let fieldsFilled = 0;
    const details = {};
    const fullName = `${profile.firstName} ${profile.lastName}`.trim();
    const nameInput = doc.querySelector('input[name="name"], input[name="fullName"]');
    if (nameInput && fullName) {
      setNativeValue(nameInput, fullName);
      fieldsFilled++;
      details["Full Name"] = fullName;
    }
    const emailInput = doc.querySelector('input[name="email"]');
    if (emailInput && profile.email) {
      setNativeValue(emailInput, profile.email);
      fieldsFilled++;
      details["Email"] = profile.email;
    }
    const phoneInput = doc.querySelector('input[name="phone"]');
    if (phoneInput && profile.phone) {
      setNativeValue(phoneInput, profile.phone);
      fieldsFilled++;
      details["Phone"] = profile.phone;
    }
    const linkedinInput = doc.querySelector(
      'input[name="urls[LinkedIn]"], input[name*="linkedin" i]'
    );
    if (linkedinInput && profile.linkedinUrl) {
      setNativeValue(linkedinInput, profile.linkedinUrl);
      fieldsFilled++;
      details["LinkedIn"] = profile.linkedinUrl;
    }
    const githubInput = doc.querySelector(
      'input[name="urls[GitHub]"], input[name*="github" i]'
    );
    if (githubInput && profile.githubUrl) {
      setNativeValue(githubInput, profile.githubUrl);
      fieldsFilled++;
      details["GitHub"] = profile.githubUrl;
    }
    const portfolioInput = doc.querySelector(
      'input[name="urls[Portfolio]"], input[name="urls[Other]"], input[name*="portfolio" i], input[name*="website" i]'
    );
    if (portfolioInput && profile.portfolioUrl) {
      setNativeValue(portfolioInput, profile.portfolioUrl);
      fieldsFilled++;
      details["Portfolio"] = profile.portfolioUrl;
    }
    const questionDivs = doc.querySelectorAll('.application-question, .custom-question, li[class*="application-question"]');
    questionDivs.forEach((qDiv) => {
      const label = qDiv.querySelector(".application-label, label")?.textContent || "";
      const wa = fillWorkAuth(qDiv, label, profile, jobCountry);
      if (wa) {
        fieldsFilled++;
        details[wa.field] = wa.yes ? "Yes" : "No";
      }
      const input = qDiv.querySelector('input[type="text"]');
      if (input && !input.value) {
        if (/location|city/i.test(label) && profile.location) {
          setNativeValue(input, profile.location);
          fieldsFilled++;
          details["Location"] = profile.location;
        }
      }
    });
    return {
      success: fieldsFilled > 0,
      fieldsFilled,
      atsType: "lever",
      message: fieldsFilled > 0 ? `Autofilled ${fieldsFilled} fields in Lever application!` : "No compatible Lever form fields found on this page.",
      details
    };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/ashby.ts
  var ENTRY = '.ashby-application-form-field-entry, [class*="_fieldEntry_"], div[class*="FormEntry"], div[class*="FormField"], [data-qa*="custom-question"]';
  function autofillAshby(profile, doc = document, jobCountry) {
    let fieldsFilled = 0;
    const details = {};
    const fill = (el, value, field) => {
      if (!el || !value || el.value) return false;
      setNativeValue(el, value);
      fieldsFilled++;
      details[field] = value;
      return true;
    };
    const q = (sel) => doc.querySelector(sel);
    const fullName = `${profile.firstName} ${profile.lastName}`.trim();
    const first = q('input[name="firstName"], input[data-qa="first-name-field"]');
    const last = q('input[name="lastName"], input[data-qa="last-name-field"]');
    fill(first, profile.firstName, "First Name");
    fill(last, profile.lastName, "Last Name");
    if (!first && !last) fill(q('input[name="_systemfield_name"], input[name="name"], input[data-qa="name-field"]'), fullName, "Full Name");
    fill(q('input[name="_systemfield_email"], input[name="email"], input[data-qa="email-field"], input[type="email"]'), profile.email, "Email");
    fill(q('input[name="phoneNumber"], input[name="phone"], input[data-qa="phone-field"], input[type="tel"]'), profile.phone, "Phone");
    fill(q('input[name="location"]:not([role="combobox"]), input[data-qa="location-field"]'), profile.location, "Location");
    const entries = Array.from(doc.querySelectorAll(ENTRY));
    const links = {
      linkedin_url: [profile.linkedinUrl, "LinkedIn"],
      github_url: [profile.githubUrl, "GitHub"],
      portfolio_url: [profile.portfolioUrl, "Portfolio"]
    };
    for (const entry of entries) {
      const labelEl = entry.querySelector('label[for], label, [class*="question-title"], [class*="label"]');
      const label = labelEl?.textContent?.trim() || "";
      const forId = labelEl?.getAttribute("for");
      const input = forId ? doc.getElementById(forId) : null;
      const link = links[canonicalKey(label) ?? ""];
      if (link && input && (input.tagName === "INPUT" || input.tagName === "TEXTAREA")) fill(input, link[0], link[1]);
      const wa = fillWorkAuth(entry, label, profile, jobCountry);
      if (wa) {
        fieldsFilled++;
        details[wa.field] = wa.yes ? "Yes" : "No";
      }
    }
    if (!entries.length) {
      fill(q('input[name*="linkedin" i], input[data-qa*="linkedin" i], input[placeholder*="linkedin.com" i]'), profile.linkedinUrl, "LinkedIn");
      fill(q('input[name*="github" i], input[data-qa*="github" i], input[placeholder*="github.com" i]'), profile.githubUrl, "GitHub");
      fill(q('input[name*="website" i], input[name*="portfolio" i], input[data-qa*="website" i], input[data-qa*="portfolio" i]'), profile.portfolioUrl, "Portfolio");
    }
    return {
      success: fieldsFilled > 0,
      fieldsFilled,
      atsType: "ashby",
      message: fieldsFilled > 0 ? `Autofilled ${fieldsFilled} fields in Ashby application!` : "No compatible Ashby form fields found on this page.",
      details
    };
  }

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/generic.ts
  function findInputByLabelPattern(doc, pattern, typeFilter = "any") {
    const isEligible = (el) => {
      if (!el) return false;
      const tag = el.tagName.toLowerCase();
      if (tag !== "input" && tag !== "textarea") return false;
      const input = el;
      if (input.disabled || /^(hidden|submit|button|radio|checkbox|file)$/.test(input.type) || input.getAttribute("role") === "combobox") {
        return false;
      }
      if (typeFilter === "input" && tag !== "input") return false;
      if (typeFilter === "textarea" && tag !== "textarea") return false;
      return true;
    };
    const labels = Array.from(doc.querySelectorAll("label"));
    for (const label of labels) {
      const text3 = label.textContent?.trim() || "";
      if (pattern.test(text3)) {
        const forId = label.getAttribute("for");
        if (forId) {
          const target = doc.getElementById(forId);
          if (isEligible(target) && !target.value) return target;
        }
        const nested = label.querySelector("input, textarea");
        if (isEligible(nested) && !nested.value) return nested;
        const parent = label.closest('div[class*="field" i], div[class*="form" i], div[class*="input" i], div[class*="group" i], tr, td') || label.parentElement;
        if (parent) {
          const sibling = parent.querySelector('input:not([type="hidden"]), textarea');
          if (isEligible(sibling) && !sibling.value) return sibling;
        }
      }
    }
    const candidates = Array.from(doc.querySelectorAll("span, div, p, legend, strong")).filter((el) => {
      if (el.children.length > 2) return false;
      const t = el.textContent?.trim() || "";
      return t.length > 2 && t.length < 80 && pattern.test(t);
    });
    for (const cand of candidates) {
      const parent = cand.closest('div[class*="field" i], div[class*="form" i], div[class*="input" i], div[class*="group" i], tr, td, section') || cand.parentElement;
      if (parent) {
        const input = parent.querySelector('input:not([type="hidden"]), textarea');
        if (isEligible(input) && !input.value) return input;
      }
    }
    return null;
  }
  function autofillGeneric(profile, doc = document, jobCountry) {
    let fieldsFilled = 0;
    const fullName = `${profile.firstName} ${profile.lastName}`.trim();
    const fillIfEmpty = (el, value) => {
      if (!el || !value || el.value) return false;
      setNativeValue(el, value);
      fieldsFilled++;
      return true;
    };
    const fillFirstSelector = (selectors, value) => {
      if (!value) return false;
      for (const selector of selectors) {
        const el = doc.querySelector(selector);
        if (el && !el.value && !el.disabled && !/^(hidden|file|radio|checkbox|submit|button)$/.test(el.type) && el.getAttribute("role") !== "combobox") {
          setNativeValue(el, value);
          fieldsFilled++;
          return true;
        }
      }
      return false;
    };
    const filledFirst = fillFirstSelector(
      [
        'input[autocomplete="given-name"]',
        'input[data-automation-id*="firstName" i]',
        'input[data-ph-id*="firstName" i]',
        'input[name*="firstName" i]',
        'input[name*="first_name" i]',
        'input[name*="fname" i]',
        'input[id*="firstName" i]',
        'input[id*="first_name" i]',
        'input[aria-label*="first name" i]',
        'input[placeholder*="first name" i]',
        'input[name="first"]'
      ],
      profile.firstName
    ) || fillIfEmpty(
      findInputByLabelPattern(doc, /\b(first\s*name|given\s*name|legal\s*first\s*name|forename|fname)\b/i, "input"),
      profile.firstName
    );
    const filledLast = fillFirstSelector(
      [
        'input[autocomplete="family-name"]',
        'input[data-automation-id*="lastName" i]',
        'input[data-ph-id*="lastName" i]',
        'input[name*="lastName" i]',
        'input[name*="last_name" i]',
        'input[name*="lname" i]:not([name*="fullname" i])',
        'input[id*="lastName" i]',
        'input[id*="last_name" i]',
        'input[aria-label*="last name" i]',
        'input[placeholder*="last name" i]',
        'input[name="last"]'
      ],
      profile.lastName
    ) || fillIfEmpty(
      findInputByLabelPattern(doc, /\b(last\s*name|family\s*name|legal\s*last\s*name|surname|lname)\b/i, "input"),
      profile.lastName
    );
    if (!filledFirst && !filledLast) {
      fillFirstSelector(
        [
          'input[autocomplete="name"]',
          'input[data-automation-id*="fullName" i]',
          'input[name*="fullName" i]',
          'input[name*="full_name" i]',
          'input[name="name" i]',
          'input[id*="fullName" i]',
          'input[id*="full_name" i]',
          'input[placeholder*="full name" i]',
          'input[aria-label*="full name" i]'
        ],
        fullName
      ) || fillIfEmpty(
        findInputByLabelPattern(doc, /\b(full\s*name|legal\s*name|your\s*name|candidate\s*name)\b/i, "input"),
        fullName
      );
    }
    fillFirstSelector(
      [
        'input[type="email"]',
        'input[autocomplete="email"]',
        'input[data-automation-id*="email" i]',
        'input[data-ph-id*="email" i]',
        'input[name*="email" i]',
        'input[id*="email" i]',
        'input[aria-label*="email" i]',
        'input[placeholder*="email" i]'
      ],
      profile.email
    ) || fillIfEmpty(
      findInputByLabelPattern(doc, /\b(e-?mail|email\s*address)\b/i, "input"),
      profile.email
    );
    fillFirstSelector(
      [
        'input[type="tel"]',
        'input[autocomplete="tel"]',
        'input[data-automation-id*="phone" i]',
        'input[data-ph-id*="phone" i]',
        'input[name*="phone" i]',
        'input[id*="phone" i]',
        'input[name*="mobile" i]',
        'input[aria-label*="phone" i]',
        'input[placeholder*="phone" i]'
      ],
      profile.phone
    ) || fillIfEmpty(
      findInputByLabelPattern(doc, /\b(phone|mobile|cell|telephone|contact\s*number)\b/i, "input"),
      profile.phone
    );
    if (profile.location) {
      const city = parseLocation(profile.location).city || profile.location;
      fillFirstSelector(
        ['input[autocomplete="address-level2"]', 'input[data-automation-id*="city" i]', 'input[data-ph-id*="city" i]', 'input[name*="city" i]', 'input[id*="city" i]', 'input[placeholder*="city" i]', 'input[aria-label*="city" i]'],
        city
      ) || fillIfEmpty(findInputByLabelPattern(doc, /^\s*(current\s*)?city\b/i, "input"), city);
      fillFirstSelector(['input[name*="location" i]', 'input[id*="location" i]', 'input[placeholder*="location" i]'], profile.location) || fillIfEmpty(findInputByLabelPattern(doc, /\b(current\s*location|^location)\b/i, "input"), profile.location);
    }
    if (profile.linkedinUrl) {
      fillFirstSelector(
        [
          'input[data-automation-id*="linkedin" i]',
          'input[data-ph-id*="linkedin" i]',
          'input[name*="linkedin" i]',
          'input[id*="linkedin" i]',
          'input[aria-label*="linkedin" i]',
          'input[placeholder*="linkedin" i]'
        ],
        profile.linkedinUrl
      ) || fillIfEmpty(
        findInputByLabelPattern(doc, /\b(linkedin|linkedin\s*url|linkedin\s*profile)\b/i, "any"),
        profile.linkedinUrl
      );
    }
    if (profile.githubUrl) {
      fillFirstSelector(
        [
          'input[data-automation-id*="github" i]',
          'input[name*="github" i]',
          'input[id*="github" i]',
          'input[aria-label*="github" i]',
          'input[placeholder*="github" i]'
        ],
        profile.githubUrl
      ) || fillIfEmpty(
        findInputByLabelPattern(doc, /\b(github|github\s*url|github\s*profile)\b/i, "any"),
        profile.githubUrl
      );
    }
    if (profile.portfolioUrl) {
      fillFirstSelector(
        [
          'input[data-automation-id*="website" i]',
          'input[name*="portfolio" i]',
          'input[name*="website" i]',
          'input[id*="portfolio" i]',
          'input[id*="website" i]',
          'input[aria-label*="portfolio" i]',
          'input[aria-label*="website" i]',
          'input[placeholder*="portfolio" i]',
          'input[placeholder*="website" i]'
        ],
        profile.portfolioUrl
      ) || fillIfEmpty(
        findInputByLabelPattern(doc, /\b(portfolio|website|personal\s*website|personal\s*site)\b/i, "any"),
        profile.portfolioUrl
      );
    }
    const groups = /* @__PURE__ */ new Set();
    for (const radio of Array.from(doc.querySelectorAll('input[type="radio"]'))) {
      const g = radio.closest('fieldset, [role="radiogroup"], [role="group"]') || radio.parentElement?.parentElement;
      if (g) groups.add(g);
    }
    for (const g of groups) {
      const names = new Set(Array.from(g.querySelectorAll('input[type="radio"]')).map((r) => r.name));
      if (names.size !== 1) continue;
      const label = `${g.querySelector("legend")?.textContent || g.getAttribute("aria-label") || g.textContent || ""} ${[...names][0]}`;
      if (fillWorkAuth(g, label, profile, jobCountry)) fieldsFilled++;
    }
    return {
      success: fieldsFilled > 0,
      fieldsFilled,
      atsType: "generic",
      message: fieldsFilled > 0 ? `Autofilled ${fieldsFilled} fields with 0 tokens consumed!` : "Found form page, but inputs were already filled or use unsupported custom structures."
    };
  }

  // roleatlas:disabled-ai
  var mapLabelsWithAI = async () => [];
  var aiRequestsSent = () => 0;

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/fieldreport.ts
  var idLike = (s) => /^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(s) || /\d{4,}/.test(s) || s.length >= 16 && /\d/.test(s) || s.length >= 20 && /^[A-Za-z0-9_-]+$/.test(s);
  function cleanPath(url) {
    let path = url;
    try {
      path = new URL(url).pathname;
    } catch {
    }
    const segs = path.split(/[?#]/)[0].split("/").filter(Boolean).slice(0, 4).map((s) => idLike(s) ? ":id" : s.slice(0, 40).toLowerCase());
    return `/${segs.join("/")}`;
  }
  var text2 = (v, max) => typeof v === "string" ? v.replace(/\s+/g, " ").trim().slice(0, max) : "";
  var looksPersonal = (s) => /[^\s@]+@[^\s@]+\.[^\s@]+|\d{7,}/.test(s);
  function describe(el, label, required, options, canonical, reason, ats, host, path) {
    const l = text2(label.replace(/[\s*✱]+$/, ""), 200);
    if (!l || looksPersonal(l)) return null;
    const opts = options.map((o) => text2(o, 80)).filter(Boolean).slice(0, 30);
    return {
      ats,
      host,
      path,
      label: l,
      canonical,
      reason,
      field: {
        type: text2(el.getAttribute("type"), 24),
        tag: el.tagName.toLowerCase(),
        role: text2(el.getAttribute("role"), 24),
        autocomplete: text2(el.getAttribute("autocomplete"), 40),
        name: text2(el.getAttribute("name"), 80),
        id: text2(el.getAttribute("id"), 80),
        required,
        ...opts.length ? { options: opts } : {}
      }
    };
  }
  function buildFieldReports(doc, url, ats, profile, ctx, opts) {
    let host = "";
    try {
      host = new URL(url).hostname.toLowerCase();
    } catch {
      return [];
    }
    const path = cleanPath(url);
    const out = [];
    const add = (r) => {
      if (r) out.push(r);
    };
    for (const q of collectQuestions(doc)) {
      if (!q.required || !q.label || q.el.closest('[aria-disabled="true"]') || q.el.readOnly || !isEmptyQuestion(q)) continue;
      const key = canonicalKey(q.label);
      let reason;
      if (key === "consent" || key === "user" || isEeoKey(key) || isConsentOptions(q.options)) reason = "needs_user";
      else if (key) reason = answerFor(q, key, profile, ctx) ? "widget_unsupported" : "no_profile_value";
      else reason = q.kind === "textarea" ? "needs_ai" : "no_match";
      add(describe(q.el, q.label, true, q.options, key ?? "", reason, ats, host, path));
    }
    for (const input of deepQueryAll(doc, 'input[type="file"]')) {
      if (input.disabled || input.files && input.files.length > 0) continue;
      const group = input.closest("[aria-required], [aria-labelledby]");
      const labelledBy = group?.getAttribute("aria-labelledby");
      const label = (labelledBy ? doc.getElementById(labelledBy)?.textContent ?? "" : "").trim() || detectQuestionText(input) || "File upload";
      const required = input.required || group?.getAttribute("aria-required") === "true" || !!input.closest('[aria-required="true"]');
      if (!required) continue;
      const isResume = /resume|résumé|\bcv\b|curriculum/i.test(`${label} ${input.name} ${input.id}`);
      add(describe(input, label, true, [], isResume ? "resume" : "", isResume ? opts.resumeProvided ? "upload_blocked" : "no_profile_value" : "no_match", ats, host, path));
    }
    return out.slice(0, 50);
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

  // data/upstream/1d5f668f2465a46534deb952a9ae9613b9f58cc3/extension/src/lib/autofill/index.ts
  var SENSITIVE = /aadhaa?r|\bpan\b|passport|\bssn\b|social security|national id|date of birth|\bdob\b|marital|religion|\bcaste\b|gender|\bsex\b|\brace\b|ethnic|veteran|disabilit|orientation|consent|privacy|\bagree|relocat|how did you (hear|find|learn)|where did you (hear|find|learn)/i;
  async function mapWithBackend(fields, platform) {
    const res = await mapLabelsWithAI(fields.map((f) => ({ label: f.label, type: f.kind, ...f.options?.length ? { options: f.options } : {} })), platform);
    const byLabel = new Map((Array.isArray(res) ? res : []).map((m) => [String(m.label), String(m.key)]));
    return fields.map((f) => {
      const k = byLabel.get(f.label.slice(0, 300));
      return k === void 0 ? void 0 : k === "unknown" || k === "eeo" ? null : k;
    });
  }
  function jobContext(url, doc, job) {
    let j = job ?? null;
    if (!j?.location || !j.company) {
      try {
        const page = extractJobDetails(url, doc);
        j = { company: j?.company || page?.company || "", location: j?.location || page?.location || "" };
      } catch {
      }
    }
    let jobCountry = countryOf(j?.location);
    if (!jobCountry) {
      const named = /* @__PURE__ */ new Set();
      for (const l of Array.from(doc.querySelectorAll('label, legend, [class*="label" i], [class*="question" i]'))) {
        const t = (l.textContent || "").replace(/\s+/g, " ").trim();
        const k = t.length < 300 ? canonicalKey(t) : null;
        const c = k === "workAuthorization" || k === "requiresSponsorship" ? countryOf(t) : null;
        if (c) named.add(c);
      }
      if (named.size === 1) jobCountry = [...named][0];
    }
    return { jobCountry, company: j?.company || "" };
  }
  async function fillByAIMapping(unmapped, p, ctx, mapLabels, known = {}, platform = "") {
    const out = {};
    const learned = {};
    const resolved = [];
    unmapped = unmapped.filter((q) => !SENSITIVE.test(q.label) && !isConsentOptions(q.options));
    if (!unmapped.length) return { filled: out, learned, resolved };
    let cache = known;
    const norm2 = unmapped.map((q) => normalizeQuestion(q.label));
    const ask = unmapped.filter((_q, i) => !(norm2[i] in cache));
    if (ask.length) {
      let keys = [];
      try {
        keys = await mapLabels(ask.map((q) => ({ label: q.label, kind: q.kind, ...q.options.length ? { options: q.options } : {} })), platform);
      } catch {
      }
      ask.forEach((q, i) => {
        if (i >= keys.length || keys[i] === void 0) return;
        learned[normalizeQuestion(q.label)] = isAIMappableKey(keys[i]) ? keys[i] : "";
      });
      cache = { ...cache, ...learned };
    }
    for (let i = 0; i < unmapped.length; i++) {
      const key = cache[norm2[i]];
      if (!key) continue;
      const q = unmapped[i];
      const hit = answerFor(q, key, p, ctx);
      if (!hit) continue;
      const set = applyAnswer(q, hit.a);
      const value = set instanceof Promise ? await set : set;
      if (!value) continue;
      const picked = q.controls.filter((c) => c.hasAttribute("data-careeragent-filled"));
      (picked.length ? picked : [q.el]).forEach(markAIMapped);
      out[q.label.slice(0, 60)] = value;
      resolved.push({ q, key });
    }
    return { filled: out, learned, resolved };
  }
  var MULTI_STEP = /* @__PURE__ */ new Set(["workday", "oracle", "successfactors", "icims", "taleo", "phenom", "darwinbox", "peoplestrong", "smartrecruiters", "csod", "eightfold", "avature"]);
  var MAX_QUESTIONS = 60;
  var CHOICE_KINDS = /* @__PURE__ */ new Set(["select", "radio", "buttons", "combobox", "dropdown"]);
  var formNote = "";
  async function fillByForm(doc, url, form) {
    const out = {};
    formNote = "";
    const qs = collectQuestions(doc).filter((q) => {
      const choice = CHOICE_KINDS.has(q.kind);
      const asked = (q.kind === "text" || q.kind === "number") && q.required && q.label.length > 25 && /\?|\b(do you|have you|are you|years of|describe|why)\b/i.test(q.label);
      if (!choice && q.kind !== "textarea" && !asked || !q.label || !isEmptyQuestion(q)) return false;
      if (choice) return true;
      return !/cover letter|additional (information|comments)|anything else/i.test(q.label);
    }).slice(0, MAX_QUESTIONS);
    if (!qs.length) return out;
    for (const q of qs) {
      if (q.kind !== "combobox" || q.options.length) continue;
      const opts = await comboboxOptions(q.el).catch(() => []);
      if (opts.length && opts.length <= 40) q.options = opts;
    }
    let d = null;
    try {
      d = extractJobDetails(url, doc);
    } catch {
    }
    const job = { title: d?.title || "Position", company: d?.company || doc.title || "Company", excerpt: (d?.description || "").slice(0, 1500) };
    let answers;
    try {
      answers = await form(qs.map((q, i) => ({
        n: i + 1,
        q: q.label.replace(/\s*\*\s*$/, "").slice(0, 300),
        ...q.options.length ? { options: q.options.slice(0, 40).map((o) => o.slice(0, 120)) } : {}
      })), job);
    } catch (e) {
      formNote = `AI answers skipped: ${e instanceof Error ? e.message : "the request failed"}`;
      return out;
    }
    for (const { n, a } of answers) {
      const q = qs[n - 1];
      const r = a.replace(/[*"]/g, "").trim();
      if (!q || !r || r === "?") continue;
      if (q.kind === "textarea") {
        setNativeValue(q.el, a.trim());
        markAIMapped(q.el);
        q.el.setAttribute("title", "Drafted by AI from your profile and resume. Read it and edit before you submit.");
        out[q.label.slice(0, 60)] = a.trim().slice(0, 60);
        continue;
      }
      const ans = /^yes\b/i.test(r) ? { text: "Yes", yes: true } : /^no\b/i.test(r) ? { text: "No", yes: false } : { text: r };
      const set = applyAnswer(q, ans);
      const value = set instanceof Promise ? await set : set;
      if (!value) continue;
      const hit = q.controls.filter((c) => c.hasAttribute("data-careeragent-filled"));
      (hit.length ? hit : [q.el]).forEach(markAIMapped);
      out[q.label.slice(0, 60)] = value;
    }
    if (!Object.keys(out).length) formNote = "AI had no answer for the open questions from your profile and resume. Add details in your profile and try again.";
    return out;
  }
  async function executeAutofill(profile, url = window.location.href, doc = document, extras = {}) {
    clearMarks(doc);
    const sentBefore = aiRequestsSent();
    const ctx = { ...jobContext(url, doc, extras.job), answers: extras.answers };
    const base = isGreenhousePage(url, doc) ? autofillGreenhouse(profile, doc, ctx.jobCountry) : isLeverPage(url, doc) ? autofillLever(profile, doc, ctx.jobCountry) : isAshbyPage(url, doc) ? autofillAshby(profile, doc, ctx.jobCountry) : autofillGeneric(profile, doc, ctx.jobCountry);
    const { filled, unmapped } = await fillQuestions(doc, profile, ctx);
    const ai = await fillByAIMapping(unmapped, profile, ctx, extras.mapLabels ?? mapWithBackend, extras.labelKeys, detectPlatform(url, doc));
    const aiMapped = ai.filled;
    const attached = await attachResume(doc, extras.resume);
    formNote = "";
    const drafted = extras.form ? await fillByForm(doc, url, extras.form) : {};
    const draftCount = Object.keys(drafted).length;
    const fromBank = filled.filter((f) => f.source === "bank").length;
    const aiCount = Object.keys(aiMapped).length;
    const fieldsFilled = base.fieldsFilled + filled.length + aiCount + draftCount + (attached ? 1 : 0);
    const details = { ...base.details || {} };
    for (const f of filled) details[f.field] = f.source === "bank" ? "Saved answer" : f.value;
    for (const [label, v] of Object.entries(aiMapped)) details[label] = `${v} (AI-mapped, check)`;
    for (const [label, v] of Object.entries(drafted)) details[label] = `${v}\u2026 (AI draft, review)`;
    if (attached) details["Resume"] = extras.resume?.name || "attached";
    const report = buildFillReport(doc);
    const platform = detectPlatform(url, doc);
    const steps = MULTI_STEP.has(platform) ? " This site applies in steps: run autofill again on each step." : "";
    let fieldReports;
    try {
      fieldReports = buildFieldReports(doc, url, platform, profile, ctx, { resumeProvided: !!extras.resume });
      const host = new URL(url).hostname.toLowerCase();
      for (const { q, key } of ai.resolved) {
        const r = describe(q.el, q.label, q.required, q.options, key, "ai_mapped", platform, host, cleanPath(url));
        if (r) fieldReports.push(r);
      }
      fieldReports = fieldReports.slice(0, 50);
    } catch {
      fieldReports = [];
    }
    return {
      ...base,
      success: fieldsFilled > 0,
      fieldsFilled,
      details,
      report,
      fieldReports,
      aiRequests: aiRequestsSent() - sentBefore,
      ...Object.keys(ai.learned).length ? { learnedLabelKeys: ai.learned } : {},
      message: fieldsFilled > 0 ? `Filled ${fieldsFilled} ${fieldsFilled === 1 ? "field" : "fields"}${fromBank ? `, ${fromBank} from saved answers` : ""}${aiCount ? `, ${aiCount} mapped by AI (check them)` : ""}${draftCount ? `, ${draftCount} drafted by AI (read them)` : ""}${attached ? ", resume attached" : ""}.${formNote ? ` ${formNote}` : ""}${leftNote(report.empty)}${steps}` : base.message
    };
  }
  function leftNote(empty) {
    const mine = (l) => {
      const k = canonicalKey(l);
      return k === "consent" || k === "user" || isEeoKey(k);
    };
    const forYou = empty.filter(mine);
    const rest = empty.length - forYou.length;
    const short = (l) => l.replace(/\s*\(.*?\)\s*/g, " ").replace(/\s+/g, " ").trim().slice(0, 40);
    return `${forYou.length ? ` Left for you: ${forYou.slice(0, 4).map(short).join(", ")}${forYou.length > 4 ? ` and ${forYou.length - 4} more` : ""} (we don't guess these).` : ""}${rest ? ` ${rest} required ${rest === 1 ? "field is" : "fields are"} still empty.` : ""}`;
  }

  // <stdin>
  globalThis.CareerAgentReference = { run: (profile, url, doc) => executeAutofill(profile, url, doc, { mapLabels: async () => [], form: void 0, resume: null }) };
})();
