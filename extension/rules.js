(() => {
  const keys = ["first_name", "last_name", "full_name", "email", "phone", "linkedin", "github", "degree", "field_of_study", "graduation_year", "full_time_years", "notice_days"];
  const aliases = {
    first_name: ["first name", "given name"], last_name: ["last name", "family name", "surname"],
    full_name: ["full name", "legal name"], email: ["email", "email address", "personal email"],
    phone: ["phone", "phone number", "mobile", "mobile number", "telephone"],
    linkedin: ["linkedin", "linkedin profile", "linkedin url", "linkedin profile url"],
    github: ["github", "github profile", "github url", "github profile url"],
    degree: ["degree", "highest degree"], field_of_study: ["field of study", "specialization", "major"],
    graduation_year: ["graduation year", "year of graduation"],
    full_time_years: ["total full time experience in years", "years of full time experience", "full time years of experience"],
    notice_days: ["notice period in days", "notice period days"]
  };
  const normalize = value => String(value || "").toLowerCase().replace(/[_*:\-?()]/g, " ").replace(/\s+/g, " ").trim();
  function validateProfile(value) {
    if (value?.schema_version !== 1 || !value.fields || typeof value.fields !== "object" || Array.isArray(value.fields)) throw new Error("Import a profile exported by the local dashboard.");
    const fields = {};
    for (const key of keys) {
      const item = value.fields[key];
      if (item === undefined || item === null || item === "") continue;
      if (!["string", "number"].includes(typeof item) || String(item).length > 300) throw new Error("Invalid profile field: " + key);
      if (["notice_days", "full_time_years", "graduation_year"].includes(key) && (!Number.isFinite(Number(item)) || Number(item) < 0)) throw new Error("Invalid numeric field: " + key);
      fields[key] = String(item);
    }
    if (!Object.keys(fields).length) throw new Error("Profile has no known fields to fill.");
    return {schema_version:1, fields};
  }
  function fieldKey(label, autocomplete = "", context = "") {
    const text = normalize(label);
    if (/reference|emergency|referral|manager|supervisor|company|employer|parent|spouse|father|mother|recruiter|password|salary|ctc|sponsor|citizenship/.test(text + " " + normalize(context))) return null;
    for (const [key, values] of Object.entries(aliases)) if (values.includes(text)) return key;
    if (text) return null;
    return {"given-name":"first_name", "family-name":"last_name", name:"full_name", email:"email", tel:"phone"}[autocomplete] || null;
  }
  function supported(url) {
    try {
      const parsed = new URL(url);
      return parsed.protocol === "https:" && ["job-boards.greenhouse.io", "boards.greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com"].includes(parsed.hostname);
    } catch {return false;}
  }
  const rules = {keys, validateProfile, fieldKey, supported};
  globalThis.ApplyRules = rules;
  if (typeof module !== "undefined") module.exports = rules;
})();
