const element = id => document.getElementById(id);
let profile = null, preview = null, tabId = null;
const message = text => {element("status").textContent = text;};
function invalidate() {preview = null; element("approve").checked = false; element("fill").disabled = true; element("fields").replaceChildren(); element("manual").replaceChildren();}
function showProfile() {
  element("profile").textContent = profile ? "Loaded for this browser session: " + (profile.fields.full_name || profile.fields.email || "candidate") + ". Review values before filling." : "No profile loaded. Export it from the dashboard's Apply assistant tab.";
  element("preview").disabled = !profile;
}
async function activeTab() {
  const [tab] = await chrome.tabs.query({active:true, currentWindow:true});
  if (!tab?.id || !ApplyRules.supported(tab.url)) throw new Error("Only direct HTTPS Greenhouse, Lever and Ashby forms are supported in this version. Other sites stay manual.");
  return tab;
}
async function invoke(action, argument) {
  const tab = await activeTab();
  if (tab.id !== tabId) throw new Error("Active tab changed. Preview this job again.");
  const results = await chrome.scripting.executeScript({target:{tabId}, func:(action, argument) => {
    if (!globalThis.WranglerApply) throw new Error("Application page changed. Preview again.");
    return globalThis.WranglerApply[action](argument);
  }, args:[action, argument]});
  return results[0].result;
}
element("import").onchange = async event => {
  invalidate();
  try {
    const file = event.target.files[0];
    if (!file || file.size > 20000) throw new Error("Choose a profile JSON file smaller than 20 KB.");
    const next = ApplyRules.validateProfile(JSON.parse(await file.text()));
    await chrome.storage.session.set({candidate:next});
    profile = next; showProfile(); message("Profile loaded in memory for this browser session. No cloud synchronization.");
  } catch (error) {message(error.message);}
};
element("forget").onclick = async () => {await chrome.storage.session.remove("candidate"); profile = null; invalidate(); showProfile(); message("Profile forgotten. Delete the downloaded private JSON separately if no longer needed.");};
element("preview").onclick = async () => {
  invalidate();
  try {
    const tab = await activeTab(); tabId = tab.id;
    await chrome.scripting.executeScript({target:{tabId}, files:["rules.js", "autofill.js"]});
    preview = await invoke("preview", profile);
    message((preview.title ? preview.title + "\n" + preview.url + "\n\n" : "") + preview.message);
    for (const field of preview.fields || []) {
      const label = document.createElement("label"); label.className = "field";
      const check = document.createElement("input"); check.type = "checkbox"; check.value = field.id; check.checked = true;
      const value = document.createElement("span"); value.className = "value"; value.textContent = field.value;
      label.append(check, document.createTextNode(" " + field.label), value); element("fields").append(label);
    }
    element("manual").textContent = (preview.manual || []).map(field => field.label + ": " + field.reason).join(" · ");
  } catch (error) {invalidate(); message(error.message);}
};
function refreshApproval() {element("fill").disabled = !preview?.token || !element("approve").checked || !element("fields").querySelector("input:checked");}
element("approve").onchange = refreshApproval;
element("fields").onchange = refreshApproval;
element("fill").onclick = async () => {
  const approved = element("approve").checked;
  const ids = Array.from(element("fields").querySelectorAll("input:checked"), field => field.value);
  if (!preview?.token || !approved || !ids.length) return;
  const token = preview.token;
  element("fill").disabled = true; element("stop").disabled = false; element("preview").disabled = true;
  element("import").disabled = true; element("forget").disabled = true;
  try {
    message("Filling selected empty fields with paced input. Do not change the page; Stop interrupts remaining characters.");
    const result = await invoke("fill", {token, ids, approved});
    message(result.message + "\nFilled: " + (result.filled?.join(", ") || "none") + "\nNeeds review: " + (result.skipped?.join(", ") || "check all remaining fields"));
  } catch (error) {message(error.message + " Check partially filled fields; nothing is marked submitted.");}
  finally {invalidate(); element("stop").disabled = true; element("import").disabled = false; element("forget").disabled = false; showProfile();}
};
element("stop").onclick = async () => {try {await invoke("cancel", null); message("Stop requested. Review any partially filled fields.");} catch (error) {message(error.message);}};
chrome.storage.session.get("candidate").then(saved => {if (saved.candidate) profile = ApplyRules.validateProfile(saved.candidate); showProfile();}).catch(error => message(error.message));
