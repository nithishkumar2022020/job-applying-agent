(() => {
  const names = {
    first_name:'First name', middle_name:'Middle name', last_name:'Last name', full_name:'Full name', email:'Email', phone:'Phone',
    national_phone:'Phone without country code', phone_country_code:'Phone country code', linkedin:'LinkedIn', github:'GitHub', portfolio:'Portfolio',
    city:'Current city', state:'Current state', country:'Country of residence', address_line1:'Address line 1', address_line2:'Address line 2', postal_code:'Postal code',
    degree:'Degree', field_of_study:'Field of study', institution:'Institution', graduation_year:'Graduation year',
    full_time_years:'Verified full-time experience (years)', full_time_months:'Verified full-time experience (months)', notice_days:'Notice period (days)',
    languages:'Known languages', gpa:'GPA / CGPA', gpa_scale:'GPA scale', available_start_date:'Available start date', current_employer:'Current employer', current_job_title:'Current job title'
  };
  const keys = Object.keys(names);
  const aliases = {
    first_name:['first name','given name','given names','given name s','forename','applicant first name','candidate first name'],
    middle_name:['middle name'], last_name:['last name','family name','surname','applicant last name'],
    full_name:['full name','legal name','applicant name','candidate name','your name','name as per government id'],
    email:['email','email address','personal email','email id','contact email','your email'],
    phone:['phone','phone number','mobile','mobile number','telephone','contact number','contact phone'],
    national_phone:['phone number without country code','mobile number without country code','national phone number'],
    phone_country_code:['phone country code','country phone code','country calling code','mobile country code','dialling code','dialing code','isd code'],
    linkedin:['linkedin','linkedin profile','linkedin url','linkedin profile url','linkedin profile link'],
    github:['github','github profile','github url','github profile url','github profile link'],
    portfolio:['portfolio','portfolio url','portfolio website','personal website','personal website url','website','website url'],
    city:['city','current city','city of residence','residential city','location city'], state:['state','state province','current state','state of residence','province'],
    country:['country','country of residence','current country','residential country'],
    address_line1:['address','street address','address line 1','address line one','current address','residential address'],
    address_line2:['address line 2','address line two','current address line 2'],
    postal_code:['postal code','zip code','zip postal code','pin code','pincode'],
    degree:['degree','highest degree','highest qualification','educational qualification','qualification'],
    field_of_study:['field of study','specialization','specialisation','major','discipline','branch of study','engineering branch'],
    institution:['institution','school','university','college','college university','school or university','university name','school name','institution name'],
    graduation_year:['graduation year','year of graduation','year of passing','passing year'],
    full_time_years:['total full time experience in years','years of full time experience','full time years of experience','full time experience years','full time experience in years'],
    full_time_months:['full time experience in months','total full time experience months','months of full time experience','full time experience months'],
    notice_days:['notice period in days','notice period days','notice days','notice period'],
    languages:['languages known','known languages','languages spoken'],
    gpa:['gpa','cgpa','cumulative gpa','cumulative grade point average','grade point average'],
    gpa_scale:['gpa scale','cgpa scale','grading scale'],
    available_start_date:['available start date','earliest start date','earliest available start date','date available','date available for work'],
    current_employer:['current employer','current company','current employer name','current company name'],
    current_job_title:['current job title','current position title','current position']
  };
  function normalize(value) {
    return String(value || '').replace(/([a-z])([A-Z])/g,'$1 $2').replace(/([A-Za-z])(\d)/g,'$1 $2').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
      .replace(/e[-_ ]?mail/g,'email').replace(/linked in/g,'linkedin').replace(/git hub/g,'github').replace(/\bfulltime\b/g,'full time').replace(/&/g,' and ').replace(/[_*:\-?()[\]/.,]/g,' ')
      .replace(/\b(optional|required|mandatory)\b/g,' ').replace(/\s+/g,' ').trim();
  }
  function employerNotice(text) {
    return /^(?:what is your |please (?:enter|provide) your |your )?(?:official )?notice period(?: in (?:days|weeks|months))? (?:with|at) your current employer(?: in (?:days|weeks|months))?$/.test(normalize(text));
  }
  function blockedReason(field) {
    const all=[field.label,field.ariaLabel,field.labelledBy,field.placeholder,field.context,field.name,field.id].map(normalize).join(' ');
    if (/\b(reference|references|referee|referees|ref|refs|emergency|referral|manager|supervisor|parent|spouse|father|mother|recruiter|guardian)\b/.test(all)) return 'Third-party contact details are not your candidate details';
    if (/\b(password|salary|ctc|compensation|pay|remuneration|wages?|earnings|income|stipend|sponsor|sponsorship|work permit|right to work|citizenship|visa|authorized|authorised|authorization|authorisation|disability|gender|ethnicity|race|veteran|consent|agree|certify|declaration|birth|religion|caste|marital|pronouns|otp|verification code|security code|aadhaar|aadhar|ssn|passport number|pan number)\b|\b(?:legally (?:work|(?:eligible|able|permitted) to work)|(?:able|eligible|permitted) to legally work)\b/.test(all)) return 'Sensitive, compensation or attestation question; answer it yourself';
    const primary=normalize(field.label||field.ariaLabel||field.labelledBy||'');
    if(employerNotice(primary)&&/\b(previous|former|prior|past|reference|referee|manager|supervisor)\b/.test(normalize(field.context)))return 'Current notice period is not a historical or third-party employment detail';
    if (/\b(company|employer)\b/.test(all)&&!aliases.current_employer.includes(primary)&&!aliases.current_job_title.includes(primary)&&!employerNotice(primary)) return 'Employment/company details are not inferred from personal contact details';
    if ((aliases.current_employer.includes(primary)||aliases.current_job_title.includes(primary))&&/\b(previous|former|prior|past|reference)\b/.test(normalize(field.context)))return 'Current employment is not a previous or third-party job record';
    if (/\b(why|describe|explain|motivation|cover letter|tell us|essay)\b/.test(all)) return 'Written screening answer is not inferred from a basic profile';
    return null;
  }
  function experienceKey(text) {
    const scope=text.replace(/^(?:(?:please )?(?:enter|provide|type)|what is)(?: your)? /,'').replace(/^your /,'')
      .replace(/\bfull time (?:professional|work) experience\b/g,'full time experience');
    for(const key of ['full_time_years','full_time_months'])if(aliases[key].includes(scope)||scope===normalize(key))return key;
    if(/^(?:(?:total|overall) )?(?:full time experience(?: in)? (?:years?|yrs?|months?)|(?:years?|yrs?|months?) of full time experience)$/.test(scope))return /\bmonths?\b/.test(scope)?'full_time_months':'full_time_years';
    return null;
  }
  function validateRecords(value) {
    if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>!['employment','education'].includes(key)))throw Error('Invalid application history');
    const result={};
    for(const kind of ['employment','education']){
      const records=value[kind]||[],ids=new Set();
      if(!Array.isArray(records)||records.length>20)throw Error('Too many history entries');
      result[kind]=records.map(record=>{
        const names=kind==='employment'?['company','title','location','city','state','country','description']:['institution','degree','field_of_study','location'];
        const allowed=['id','confirmed','start_month','end_month',...names,...(kind==='employment'?['current','employment_type']:['gpa','gpa_scale'])];
        if(!record||typeof record!=='object'||Array.isArray(record)||Object.keys(record).some(key=>!allowed.includes(key))||typeof record.id!=='string'||!/^[-A-Za-z0-9_]{1,80}$/.test(record.id)||ids.has(record.id)||record.confirmed!==undefined&&typeof record.confirmed!=='boolean')throw Error('Invalid history identity or confirmation');
        ids.add(record.id);const entry={id:record.id,confirmed:record.confirmed===true};
        for(const name of names){const item=record[name]??'';if(typeof item!=='string'||item.length>(name==='description'?2000:300)||/[\x00-\x08\x0b-\x1f\x7f]/.test(item))throw Error('Invalid history text');if(item.trim())entry[name]=item.trim();}
        for(const name of ['start_month','end_month']){const item=record[name]??'';if(typeof item!=='string'||item&&!/^(19|20)\d{2}-(0[1-9]|1[0-2])$/.test(item))throw Error('Invalid history month');if(item)entry[name]=item;}
        if(entry.start_month&&entry.end_month&&entry.end_month<entry.start_month)throw Error('History dates are reversed');
        if(kind==='employment'){
          if(record.current!==undefined&&typeof record.current!=='boolean'||!['','full_time','internship','part_time','contract'].includes(record.employment_type??''))throw Error('Invalid history work type/status');
          entry.current=record.current===true;entry.employment_type=record.employment_type??'';
          if(entry.current&&entry.end_month)throw Error('Current role has an end month');
          if(entry.confirmed&&(!entry.company||!entry.title))throw Error('Confirmed work needs company and title');
        }else{
          for(const name of ['gpa','gpa_scale'])if(record[name]!==undefined&&record[name]!==null){if(typeof record[name]!=='number'||!Number.isFinite(record[name])||record[name]<0||name==='gpa_scale'&&record[name]===0)throw Error('Invalid history grading');entry[name]=record[name];}
          if(entry.gpa!==undefined&&entry.gpa_scale!==undefined&&entry.gpa>entry.gpa_scale)throw Error('History grade exceeds scale');
          if(entry.confirmed&&(!entry.institution||!entry.degree))throw Error('Confirmed education needs school and degree');
        }
        return entry;
      });
    }
    return result;
  }
  function validateProfile(value) {
    if(value?.schema_version!==1||!value.fields||typeof value.fields!=='object'||Array.isArray(value.fields))throw new Error('Import a profile exported by the local dashboard.');
    const fields={};
    for(const key of keys){
      const item=value.fields[key];
      if(item===undefined||item===null||String(item).trim()==='')continue;
      if(!['string','number'].includes(typeof item)||String(item).length>300)throw new Error('Invalid profile field: '+key);
      if(['notice_days','full_time_years','full_time_months','graduation_year'].includes(key)&&(!Number.isFinite(Number(item))||Number(item)<0))throw new Error('Invalid numeric field: '+key);
      if(['gpa','gpa_scale'].includes(key)&&(!Number.isFinite(Number(item))||Number(item)<0||(key==='gpa_scale'&&Number(item)===0)))throw new Error('Invalid grading value: '+key);
      if(key==='available_start_date'&&(!/^\d{4}-\d{2}-\d{2}$/.test(String(item))||!Number.isFinite(Date.parse(item))||new Date(item).toISOString().slice(0,10)!==item))throw new Error('Invalid available start date');
      fields[key]=String(item).trim();
    }
    if(fields.full_time_years!==undefined&&fields.full_time_months!==undefined&&Math.abs(Number(fields.full_time_years)*12-Number(fields.full_time_months))>.0001)throw new Error('Full-time years and months disagree; review your profile.');
    if(fields.full_time_months===undefined&&fields.full_time_years!==undefined&&Number.isInteger(Number(fields.full_time_years)*12))fields.full_time_months=String(Number(fields.full_time_years)*12);
    if(fields.full_time_years===undefined&&fields.full_time_months!==undefined)fields.full_time_years=String(Number(fields.full_time_months)/12);
    const digits=(fields.phone||'').replace(/\D/g,''), prefix=(fields.phone_country_code||'').replace(/\D/g,'');
    if(!fields.national_phone&&prefix&&digits.startsWith(prefix)&&digits.length>prefix.length+6)fields.national_phone=digits.slice(prefix.length);
    const records=value.records!==undefined?validateRecords(value.records):undefined;
    if(!Object.keys(fields).length&&!Object.values(records||{}).some(entries=>entries.some(entry=>entry.confirmed)))throw new Error('Profile has no known fields to fill.');
    return {schema_version:1,fields,...(records?{records}:{})};
  }
  function matchField(field) {
    const blocked=blockedReason(field);
    if(blocked)return {key:null,confidence:0,reason:blocked,blocked:true};
    if(employerNotice(field.label||field.ariaLabel||field.labelledBy||''))return {key:'notice_days',confidence:.88,reason:'Current-employer notice question: review your saved notice period; this does not confirm an employer or contractual obligation'};
    const linkLabel=String(field.label||field.ariaLabel||field.labelledBy||'');
    if((/\//.test(linkLabel)||/\bor\b/i.test(linkLabel))&&/^(?:github (?:or )?portfolio|portfolio (?:or )?github)(?: url| link| profile)?$/.test(normalize(linkLabel)))return {key:'portfolio',alternatives:['github'],confidence:1,reason:'This field explicitly accepts either your saved portfolio or GitHub URL'};
    const label=normalize(field.label), context=normalize(field.context);
    const human=[label,normalize(field.ariaLabel),normalize(field.labelledBy),normalize(field.placeholder)].filter(Boolean);
    const signals=human.concat(normalize(field.name),normalize(field.id)), all=signals.join(' ');
    const experienceSignals=human.length?human:signals;
    if(experienceSignals.some(text=>/\bexperience\b/.test(text)&&!experienceKey(text)))return {key:null,confidence:0,reason:'Experience scope or units are unclear; do not substitute total full-time experience for skill-specific years or internships',blocked:/\b(full time|python|java|rag|llm|react|sql|aws|azure|relevant|internships?)\b/.test(all)};
    if(experienceSignals.some(text=>experienceKey(text))&&/\b(python|java|rag|llm|react|sql|aws|azure|skills?|relevant|internships?)\b/.test(all+' '+context))return {key:null,confidence:0,reason:'Skill-specific or internship experience is not total full-time experience',blocked:true};
    const preference=/\b(preferred|desired|job location|relocation|permanent|previous|former|mailing|billing|shipping|office)\b/;
    const locationField=/\b(city|state|country|location|address|zip|postal)\b/.test(all)||/address|country-name|postal-code/.test(field.autocomplete||'');
    if(human.some(text=>/\b(preferred|desired|job location|relocation)\b/.test(text))||(locationField&&preference.test(all+' '+context)))return {key:null,confidence:0,reason:'Requested preferences or non-current addresses are not inferred from your current details'};
    if(/\baddress line (?:3|three)\b|\b(apartment|suite|landmark)\b|\b(?:unit|building|house|flat) (?:number|no)\b|\b(?:full|complete) (?:postal |residential |current )?address\b/.test(all))return {key:null,confidence:0,reason:'Additional or complete address components are not inferred from address line 1'};
    const educationContext=/\b(education|academic|institution|university|college|school|degree|graduation|qualification)\b/.test(context);
    if(educationContext&&(locationField||human.some(text=>/^(?:name|your name)$/.test(text))))return {key:null,confidence:0,reason:'Institution name/address is not the candidate name/current address'};
    if(/\b(education|institution|university|college|school|degree|graduation|passing|qualification)\b/.test(all+' '+context)&&/\b(high school|secondary|10th|12th|ssc|hsc|diploma|masters?|postgraduate|phd|doctorate)\b/.test(all+' '+context))return {key:null,confidence:0,reason:'Education level differs or is unconfirmed; choose the institution/degree/year manually'};
    if(/\b(graduation|passing)\b/.test(all)&&human.some(text=>/\b(months?|dates?|days?|mm|dd|start|expected|anticipated)\b/.test(text)))return {key:null,confidence:0,reason:'A graduation year is not a month/date or an expected completion date'};
    const evidence=[['label',label,.98],['ARIA label',normalize(field.ariaLabel),.97],['linked label',normalize(field.labelledBy),.97],['placeholder',normalize(field.placeholder),.85],['field name',normalize(field.name),.85],['field ID',normalize(field.id),.75]];
    const matches=[];
    for(const [origin,text,score]of evidence){
      if(!text)continue;
      const experience=experienceKey(text);
      if(experience)matches.push({key:experience,confidence:score,reason:'Explicit total full-time experience scope and units in '+origin});
      if(/^(?:gpa|cgpa|cumulative gpa|grade point average) (?:out of )?\d+(?: \d+)?$/.test(text))matches.push({key:'gpa',confidence:score,reason:'Explicit GPA/CGPA field; grading scale must match before filling'});
      for(const [key,values]of Object.entries(aliases)){
        if(values.includes(text)||text===normalize(key))matches.push({key,confidence:score,reason:'Matched '+origin+' to '+names[key]});
        else if(values.includes(text.replace(/^(?:(?:please )?(?:enter|provide|type)|what is)(?: your)? /,'').replace(/^your /,''))&&text!==text.replace(/^(?:(?:please )?(?:enter|provide|type)|what is)(?: your)? /,'').replace(/^your /,''))matches.push({key,confidence:score-.02,reason:'Matched phrased '+origin+' to '+names[key]});
      }
    }
    const autocomplete=String(field.autocomplete||'').split(/\s+/).at(-1);
    const auto={'given-name':'first_name','additional-name':'middle_name','family-name':'last_name',name:'full_name',email:'email',tel:'phone','tel-national':'national_phone','tel-country-code':'phone_country_code','address-level2':'city','address-level1':'state','country-name':'country','street-address':'address_line1','address-line1':'address_line1','address-line2':'address_line2','postal-code':'postal_code'}[autocomplete];
    if(auto)matches.push({key:auto,confidence:.99,reason:'Browser autocomplete identifies '+names[auto]});
    if(!label&&!field.ariaLabel&&!field.labelledBy&&field.type==='email')matches.push({key:'email',confidence:.9,reason:'Native email control; no conflicting section or label'});
    if(label==='name'&&/personal|applicant|candidate|contact details/.test(context))matches.push({key:'full_name',confidence:.94,reason:'Name in candidate/personal details section'});
    if(!matches.length)return {key:null,confidence:0,reason:'No reliable profile match; choose a known detail or answer manually'};
    matches.sort((first,second)=>second.confidence-first.confidence);
    const best=matches[0];
    if(matches.some(match=>match.key!==best.key&&match.confidence>=best.confidence-.06))return {key:null,confidence:0,reason:'Field signals conflict; choose the correct mapping manually'};
    if(best.key==='portfolio'&&['website','website url'].includes(label))return {...best,confidence:.85,reason:'Generic website field: review that your portfolio belongs here, not another professional link'};
    return best;
  }
  function fieldKey(label,autocomplete='',context='') {return matchField({label,autocomplete,context}).key;}
  function optionMatch(key,value,options,context={}) {
    const usable=options.filter(option=>!option.disabled&&String(option.value)!==''&&!/^(select|choose|please select)\b/.test(normalize(option.text)));
    const raw=String(value).trim().toLowerCase();
    const exact=usable.filter(option=>String(option.text).trim().toLowerCase()===raw);
    if(exact.length===1)return exact[0];
    const canonical=text=>{
      const normalized=normalize(text);
      if(key==='phone_country_code'){
        const codes=String(text).match(/\+\d{1,4}\b/g)||[];
        if(codes.length===1&&!/\d/.test(String(text).replace(codes[0],'')))return codes[0];
      }
      if(key==='degree'&&['btech','b tech','bachelor of technology'].includes(normalized))return 'btech';
      if(key==='field_of_study'&&['ece','electronics and communication engineering','electronics communication engineering'].includes(normalized))return 'ece';
      if(key==='notice_days'&&Number(value)===0&&['immediate','immediately','immediate joiner','0','0 days'].includes(normalized))return '0';
      return normalized;
    };
    const target=canonical(value), matching=usable.filter(option=>canonical(option.text)===target);
    if(matching.length===1)return matching[0];
    if(key==='city'&&typeof context.state==='string'&&context.state.trim()&&typeof context.country==='string'&&context.country.trim()){
      const located=usable.filter(option=>{
        const parts=String(option.text).split(',').map(normalize);
        return parts.length===3&&parts[0]===normalize(value)&&parts[1]===normalize(context.state)&&parts[2]===normalize(context.country);
      });
      if(located.length===1)return located[0];
    }
    if(key==='country'&&/^\+\d{1,4}$/.test(context.phone_country_code||'')){
      const paired=usable.filter(option=>{
        const parts=String(option.text).trim().match(/^(.+?)\s*(?:\((\+\d{1,4})\)|(\+\d{1,4}))$/);
        return parts&&normalize(parts[1])===normalize(value)&&(parts[2]||parts[3])===context.phone_country_code;
      });
      if(paired.length===1)return paired[0];
    }
    if(['full_time_years','full_time_months','notice_days','graduation_year'].includes(key)){
      const amount=Number(value);
      const numeric=usable.filter(option=>{
        const text=String(option.text).toLowerCase().trim();
        const single=text.match(/^(\d+(?:\.\d+)?)\s*(years?|months?|days?)?$/);
        if(single){
          if(single[2]&&key==='full_time_years'&&!single[2].startsWith('year'))return false;
          if(single[2]&&key==='full_time_months'&&!single[2].startsWith('month'))return false;
          if(single[2]&&key==='notice_days'&&!single[2].startsWith('day'))return false;
          if(single[2]&&key==='graduation_year'&&!single[2].startsWith('year'))return false;
          return Number(single[1])===amount;
        }
        const range=text.match(/^(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*(years?|months?)$/);
        return Boolean(range&&((key==='full_time_years'&&range[3].startsWith('year'))||(key==='full_time_months'&&range[3].startsWith('month')))&&amount>=Number(range[1])&&amount<=Number(range[2]));
      });
      if(numeric.length===1)return numeric[0];
    }
    return null;
  }
  function supported(url){
    try{
      const parsed=new URL(url), hosts=['jobs.lever.co','jobs.ashbyhq.com','boards.greenhouse.io','job-boards.greenhouse.io'];
      return parsed.protocol==='https:'&&!parsed.username&&!parsed.password&&!hosts.some(host=>parsed.hostname.startsWith(host+'.'));
    }catch{return false;}
  }
  const rules={keys,names,normalize,validateProfile,fieldKey,matchField,blockedReason,optionMatch,supported};
  globalThis.ApplyRules=rules;
  if(typeof module!=='undefined')module.exports=rules;
})();
