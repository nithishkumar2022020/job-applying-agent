(() => {
  const names = {
    first_name:'First name', middle_name:'Middle name', last_name:'Last name', full_name:'Full name', email:'Email', phone:'Phone',
    national_phone:'Phone without country code', phone_country_code:'Phone country code', linkedin:'LinkedIn', github:'GitHub', portfolio:'Portfolio',
    city:'Current city', state:'Current state', country:'Country of residence', address_line1:'Address', postal_code:'Postal code',
    degree:'Degree', field_of_study:'Field of study', institution:'Institution', graduation_year:'Graduation year',
    full_time_years:'Verified full-time experience (years)', full_time_months:'Verified full-time experience (months)', notice_days:'Notice period (days)'
  };
  const keys = Object.keys(names);
  const aliases = {
    first_name:['first name','given name','forename','applicant first name','candidate first name'],
    middle_name:['middle name'], last_name:['last name','family name','surname','applicant last name'],
    full_name:['full name','legal name','applicant name','candidate name','your name','name as per government id'],
    email:['email','email address','personal email','email id','contact email','your email'],
    phone:['phone','phone number','mobile','mobile number','telephone','contact number','contact phone'],
    national_phone:['phone number without country code','mobile number without country code','national phone number'],
    phone_country_code:['phone country code','mobile country code','dialling code','dialing code','isd code'],
    linkedin:['linkedin','linkedin profile','linkedin url','linkedin profile url','linkedin profile link'],
    github:['github','github profile','github url','github profile url','github profile link'],
    portfolio:['portfolio','portfolio url','portfolio website','personal website','personal website url'],
    city:['city','current city','city of residence','residential city'], state:['state','state province','current state','state of residence','province'],
    country:['country','country of residence','current country','residential country'],
    address_line1:['address','street address','address line 1','address line one','current address','residential address'],
    postal_code:['postal code','zip code','zip postal code','pin code','pincode'],
    degree:['degree','highest degree','highest qualification','educational qualification','qualification'],
    field_of_study:['field of study','specialization','specialisation','major','discipline','branch of study','engineering branch'],
    institution:['institution','school','university','college','college university','university name','school name','institution name'],
    graduation_year:['graduation year','year of graduation','year of passing','passing year'],
    full_time_years:['total full time experience in years','years of full time experience','full time years of experience','full time experience years','full time experience in years'],
    full_time_months:['full time experience in months','total full time experience months','months of full time experience','full time experience months'],
    notice_days:['notice period in days','notice period days','notice days','notice period']
  };
  function normalize(value) {
    return String(value || '').replace(/([a-z])([A-Z])/g,'$1 $2').replace(/([A-Za-z])(\d)/g,'$1 $2').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
      .replace(/e[-_ ]?mail/g,'email').replace(/linked in/g,'linkedin').replace(/\bfulltime\b/g,'full time').replace(/&/g,' and ').replace(/[_*:\-?()[\]/.,]/g,' ')
      .replace(/\b(optional|required|mandatory)\b/g,' ').replace(/\s+/g,' ').trim();
  }
  function blockedReason(field) {
    const label=normalize(field.label), context=normalize(field.context);
    const all=[label,context,normalize(field.name),normalize(field.id)].join(' ');
    if (/\b(reference|references|referee|emergency|referral|manager|supervisor|parent|spouse|father|mother|recruiter|guardian)\b/.test(all)) return 'Third-party contact details are not your candidate details';
    if (/\b(password|salary|ctc|compensation|sponsor|citizenship|visa|authorized|authorised|authorization|authorisation|disability|gender|ethnicity|race|veteran|consent|agree|certify|declaration|birth|religion|caste|marital|pronouns|otp|verification code|security code|aadhaar|aadhar|ssn|passport number|pan number)\b/.test(label+' '+context)) return 'Sensitive, compensation or attestation question; answer it yourself';
    if (/\b(company|employer)\b/.test(label+' '+context)) return 'Employment/company details are not inferred from personal contact details';
    if (/\b(why|describe|explain|motivation|cover letter|tell us|essay)\b/.test(label)) return 'Written screening answer is not inferred from a basic profile';
    return null;
  }
  function validateProfile(value) {
    if(value?.schema_version!==1||!value.fields||typeof value.fields!=='object'||Array.isArray(value.fields))throw new Error('Import a profile exported by the local dashboard.');
    const fields={};
    for(const key of keys){
      const item=value.fields[key];
      if(item===undefined||item===null||String(item).trim()==='')continue;
      if(!['string','number'].includes(typeof item)||String(item).length>300)throw new Error('Invalid profile field: '+key);
      if(['notice_days','full_time_years','full_time_months','graduation_year'].includes(key)&&(!Number.isFinite(Number(item))||Number(item)<0))throw new Error('Invalid numeric field: '+key);
      fields[key]=String(item).trim();
    }
    if(fields.full_time_years!==undefined&&fields.full_time_months!==undefined&&Math.abs(Number(fields.full_time_years)*12-Number(fields.full_time_months))>.0001)throw new Error('Full-time years and months disagree; review your profile.');
    if(fields.full_time_months===undefined&&fields.full_time_years!==undefined&&Number.isInteger(Number(fields.full_time_years)*12))fields.full_time_months=String(Number(fields.full_time_years)*12);
    if(fields.full_time_years===undefined&&fields.full_time_months!==undefined)fields.full_time_years=String(Number(fields.full_time_months)/12);
    const digits=(fields.phone||'').replace(/\D/g,''), prefix=(fields.phone_country_code||'').replace(/\D/g,'');
    if(!fields.national_phone&&prefix&&digits.startsWith(prefix)&&digits.length>prefix.length+6)fields.national_phone=digits.slice(prefix.length);
    if(!Object.keys(fields).length)throw new Error('Profile has no known fields to fill.');
    return {schema_version:1,fields};
  }
  function matchField(field) {
    const blocked=blockedReason(field);
    if(blocked)return {key:null,confidence:0,reason:blocked,blocked:true};
    const label=normalize(field.label), context=normalize(field.context);
    if(/\bexperience\b/.test(label)&&!label.includes('full time'))return {key:null,confidence:0,reason:'Experience scope or units are unclear; do not substitute total full-time experience for skill-specific years or internships',blocked:/\b(python|java|rag|llm|react|sql|aws|azure|relevant)\b/.test(label)};
    const preference=/preferred|desired|job location|relocation/;
    const locationField=/\b(city|state|country|location|address|zip|postal)\b/.test(label+' '+normalize(field.name));
    if(preference.test(label)||(locationField&&preference.test(context+' '+normalize(field.name))))return {key:null,confidence:0,reason:'Requested preferences are not inferred from your current address'};
    const evidence=[['label',label,.98],['ARIA label',normalize(field.ariaLabel),.97],['linked label',normalize(field.labelledBy),.97],['placeholder',normalize(field.placeholder),.85],['field name',normalize(field.name),.85],['field ID',normalize(field.id),.75]];
    const matches=[];
    if(label.includes('full time')&&label.includes('experience')){
      const key=/\bmonths?\b/.test(label)?'full_time_months':/\b(years?|yrs?)\b/.test(label)?'full_time_years':null;
      if(key)matches.push({key,confidence:.96,reason:'Explicit full-time experience scope and '+(key.endsWith('months')?'month':'year')+' units'});
    }
    for(const [origin,text,score]of evidence){
      if(!text)continue;
      for(const [key,values]of Object.entries(aliases)){
        if(values.includes(text)||text===normalize(key))matches.push({key,confidence:score,reason:'Matched '+origin+' to '+names[key]});
        else if(values.includes(text.replace(/^(?:(?:please )?(?:enter|provide|type)|what is)(?: your)? /,'').replace(/^your /,''))&&text!==text.replace(/^(?:(?:please )?(?:enter|provide|type)|what is)(?: your)? /,'').replace(/^your /,''))matches.push({key,confidence:score-.02,reason:'Matched phrased '+origin+' to '+names[key]});
      }
    }
    const autocomplete=String(field.autocomplete||'').split(/\s+/).at(-1);
    const auto={'given-name':'first_name','additional-name':'middle_name','family-name':'last_name',name:'full_name',email:'email',tel:'phone','tel-national':'national_phone','tel-country-code':'phone_country_code','address-level2':'city','address-level1':'state','country-name':'country','street-address':'address_line1','address-line1':'address_line1','postal-code':'postal_code'}[autocomplete];
    if(auto)matches.push({key:auto,confidence:.99,reason:'Browser autocomplete identifies '+names[auto]});
    if(!label&&!field.ariaLabel&&!field.labelledBy&&field.type==='email')matches.push({key:'email',confidence:.9,reason:'Native email control; no conflicting section or label'});
    if(label==='name'&&/personal|applicant|candidate|contact details/.test(context))matches.push({key:'full_name',confidence:.94,reason:'Name in candidate/personal details section'});
    if(!matches.length)return {key:null,confidence:0,reason:'No reliable profile match; choose a known detail or answer manually'};
    matches.sort((first,second)=>second.confidence-first.confidence);
    const best=matches[0];
    if(matches.some(match=>match.key!==best.key&&match.confidence>=best.confidence-.06))return {key:null,confidence:0,reason:'Field signals conflict; choose the correct mapping manually'};
    return best;
  }
  function fieldKey(label,autocomplete='',context='') {return matchField({label,autocomplete,context}).key;}
  function optionMatch(key,value,options) {
    const usable=options.filter(option=>!option.disabled&&String(option.value)!==''&&!/^(select|choose|please select)\b/.test(normalize(option.text)));
    const raw=String(value).trim().toLowerCase();
    const exact=usable.filter(option=>String(option.text).trim().toLowerCase()===raw);
    if(exact.length===1)return exact[0];
    const canonical=text=>{
      const normalized=normalize(text);
      if(key==='degree'&&['btech','b tech','bachelor of technology'].includes(normalized))return 'btech';
      if(key==='field_of_study'&&['ece','electronics and communication engineering','electronics communication engineering'].includes(normalized))return 'ece';
      if(key==='notice_days'&&Number(value)===0&&['immediate','immediately','immediate joiner','0','0 days'].includes(normalized))return '0';
      return normalized;
    };
    const target=canonical(value), matching=usable.filter(option=>canonical(option.text)===target);
    if(matching.length===1)return matching[0];
    if(['full_time_years','full_time_months','notice_days','graduation_year'].includes(key)){
      const amount=Number(value);
      const numeric=usable.filter(option=>{
        const text=String(option.text).toLowerCase().trim();
        const single=text.match(/^(\d+(?:\.\d+)?)\s*(years?|months?|days?)?$/);
        if(single){
          if(single[2]&&key==='full_time_years'&&!single[2].startsWith('year'))return false;
          if(single[2]&&key==='full_time_months'&&!single[2].startsWith('month'))return false;
          if(single[2]&&key==='notice_days'&&!single[2].startsWith('day'))return false;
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
