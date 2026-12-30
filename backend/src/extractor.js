import { loadRules } from './config.js';

export const FIELD_LABELS = {
  manufacturer: 'Manufacturer / Packer / Importer Details', net_quantity: 'Net Quantity',
  mrp: 'Maximum Retail Price (MRP)', mfg_date: 'Month & Year of Manufacture / Packing',
  consumer_care: 'Consumer Care Details', country_of_origin: 'Country of Origin',
};
const rx = {
  pin: /\b([1-9][0-9]{5})\b/,
  email: /[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/,
  phone: /(?:\+91[-\s]?|0)?(?:1800[-\s]?\d{3,4}[-\s]?\d{3,4}|[6-9]\d{9}|\d{3,4}[-\s]?\d{6,8})/,
  qtyKey: /\b(?:net\s*qty\.?|net\s*quantity|net\s*wt\.?|net\s*weight|net\s*vol\.?|net\s*volume|net\s*content|contents|शुद्ध\s*मात्रा|नेट\s*वजन)\b/i,
  qty: /\b(\d+(?:\.\d+)?)\s*(kg|kgs|g|gms|gm|ml\.?|l|ltrs?|pcs|nos|units?|pc|u|n)\b/i,
  mrpKey: /\b(?:m\.?r\.?p\.?|max\.?\s*retail\s*price|maximum\s*retail\s*price|retail\s*price|अधिकतम\s*खुदरा\s*मूल्य)\b/i,
  price: /(?:m\.?r\.?p\.?\s*[:\-]?\s*)?(?:rs\.?|₹|inr)\s*[:\-]?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)|m\.?r\.?p\.?\s*[:\-]?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)/i,
  inclusive: /(?:incl\.?|inclusive)\s*(?:of)?\s*all\s*tax(?:es)?|सभी\s*करों\s*सहित/i,
  dateKey: /\b(?:mfg\.?|mfd\.?|pkd\.?|packed\s*on|date\s*of\s*mfg|date\s*of\s*manufacture|date\s*of\s*packing|imported\s*on|import\s*date|best\s*before|उत्पादन)\b/i,
  dateNum: /\b(\d{1,2})\s*[/-]\s*(20\d{2})\b/,
  dateName: /\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)[a-z]*[\s,/-]*(20\d{2})\b/i,
  mfgKey: /\b(?:mfd\.?\s*by|manufactured\s*by|packed\s*by|pkd\.?\s*by|marketed\s*by|mktd\.?\s*by|imported\s*by|निर्माता|पैकर)\b/i,
  careKey: /\b(?:customer\s*care|consumer\s*care|grievance|helpline|toll\s*free|complaint|feedback|ग्राहक\s*सेवा)\b/i,
  originKey: /(?:country\s+of\s+origin|made\s+in|product\s+of|origin\s*[:\-]|manufactured\s+in)/i,
  origin: /(?:country\s+of\s+origin|made\s+in|product\s+of|manufactured\s+in)\s*[:\-]?\s*([A-Za-z][A-Za-z\s]{1,35})/i,
};
const normalizeUnit = (unit) => ({gm:'g',gms:'g',g:'g',kgs:'kg',kg:'kg','ml.':'ml',ml:'ml',ltr:'l',ltrs:'l',l:'l',pcs:'pcs',pc:'pcs',nos:'pcs',unit:'pcs',units:'pcs',u:'pcs',n:'pcs'}[unit.toLowerCase()] || unit.toLowerCase());
const union = (boxes) => {
  const b=boxes.filter(Boolean); if(!b.length) return null;
  const x=Math.min(...b.map(v=>v.x)),y=Math.min(...b.map(v=>v.y)),x2=Math.max(...b.map(v=>v.x+v.w)),y2=Math.max(...b.map(v=>v.y+v.h));
  return {x,y,w:Math.max(1,x2-x),h:Math.max(1,y2-y)};
};
function dateMeta(text) {
  let m=text.match(rx.dateNum); if(m) {const month=+m[1],year=+m[2]; return {month,year,is_valid_date:month>=1&&month<=12&&year>=2010&&year<=2035,raw_date_token:m[0]};}
  m=text.match(rx.dateName); if(m){const month=['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'].indexOf(m[1].slice(0,3).toLowerCase())+1,year=+m[2];return {month,year,is_valid_date:!!month&&year>=2010&&year<=2035,raw_date_token:m[0]};}
  return {month:null,year:null,is_valid_date:false,raw_date_token:null};
}
function bestLine(lines, predicate) { return lines.find(({text})=>predicate(text)); }
function makeField(name, line, value, meta={}) {
  return {field_name:name,display_label:FIELD_LABELS[name],extracted_value:value||null,confidence:line?.confidence||0,bbox:line?.bbox||null,image_id:line?.image_id||null,panel_type:line?.panel_type||null,extra_meta:{...meta,is_pdp:!!line?.is_pdp,image_width_px:line?.width_px,bbox_height_px:line?.bbox?.h},needs_manual_verify:!value||(line?.confidence||0)<(loadRules().config.low_confidence_threshold||0.7),is_manually_verified:false};
}
export function extractFields(records) {
  const lines=records.flatMap((r)=>r.lines.map((line)=>({...line,image_id:r.image_id,panel_type:r.panel_type,is_pdp:r.is_principal_display_panel,width_px:r.width_px})));
  const mfg=bestLine(lines,t=>rx.mfgKey.test(t));
  const qty=bestLine(lines,t=>rx.qtyKey.test(t)&&rx.qty.test(t));
  const qtyMatch=qty?.text.match(rx.qty);
  const mrp=bestLine(lines,t=>rx.mrpKey.test(t)&&rx.price.test(t));
  const priceMatch=mrp?.text.match(rx.price);
  const date=bestLine(lines,t=>rx.dateKey.test(t)&&(rx.dateNum.test(t)||rx.dateName.test(t)));
  const care=bestLine(lines,t=>rx.careKey.test(t)&&(rx.phone.test(t)||rx.email.test(t)));
  const origin=bestLine(lines,t=>rx.originKey.test(t));
  const originMatch=origin?.text.match(rx.origin);
  const numeric=qtyMatch?Number(qtyMatch[1]):null,rawUnit=qtyMatch?.[2]?.toLowerCase()||null;
  const amount=priceMatch?Number((priceMatch[1]||priceMatch[2]).replaceAll(',','')):null;
  const d=date?dateMeta(date.text):dateMeta('');
  const ccPhone=care?.text.match(rx.phone)?.[0]||null,ccEmail=care?.text.match(rx.email)?.[0]||null;
  const importedKeywords=loadRules().config.imported_keywords||[];
  const allText=lines.map(l=>l.text).join('\n').toLowerCase();
  const country=originMatch?.[1]?.trim()|| (origin?.text.match(/\bindia\b/i)?.[0]||null);
  return [
    makeField('manufacturer',mfg,mfg?.text||null,{has_pin_code:!!mfg?.text.match(rx.pin),pin_code:mfg?.text.match(rx.pin)?.[1]||null}),
    makeField('net_quantity',qty,qtyMatch?.[0]||null,{numeric_value:numeric,unit_raw:rawUnit,unit_normalized:rawUnit?normalizeUnit(rawUnit):null,is_standard_unit:rawUnit?['g','kg','ml','l','pcs'].includes(normalizeUnit(rawUnit)):false}),
    makeField('mrp',mrp,mrp?.text||null,{primary_amount:amount,all_mrps:amount===null?[]:[amount],has_inclusive_taxes:!!mrp?.text.match(rx.inclusive)}),
    makeField('mfg_date',date,date?.text||null,d),
    makeField('consumer_care',care,care?.text||null,{has_phone:!!ccPhone,has_email:!!ccEmail,phone:ccPhone,email:ccEmail}),
    makeField('country_of_origin',origin,country?origin?.text||country:null,{country,is_imported:importedKeywords.some(k=>allText.includes(k.toLowerCase()))}),
  ];
}
export function reparseFieldMetadata(name,value,existing={}) {
  const text=String(value||'').trim(); const meta={...existing};
  if(name==='manufacturer'){meta.pin_code=text.match(rx.pin)?.[1]||null;meta.has_pin_code=!!meta.pin_code;}
  if(name==='net_quantity'){const m=text.match(rx.qty);meta.numeric_value=m?Number(m[1]):null;meta.unit_raw=m?.[2]?.toLowerCase()||null;meta.unit_normalized=m?normalizeUnit(m[2]):null;meta.is_standard_unit=!!m&&['g','kg','ml','l','pcs'].includes(meta.unit_normalized);}
  if(name==='mrp'){const m=text.match(rx.price);const amount=m?Number((m[1]||m[2]).replaceAll(',','')):null;meta.primary_amount=amount;meta.all_mrps=amount===null?[]:[amount];meta.has_inclusive_taxes=!!text.match(rx.inclusive);}
  if(name==='mfg_date')Object.assign(meta,dateMeta(text));
  if(name==='consumer_care'){meta.phone=text.match(rx.phone)?.[0]||null;meta.email=text.match(rx.email)?.[0]||null;meta.has_phone=!!meta.phone;meta.has_email=!!meta.email;}
  if(name==='country_of_origin'){meta.country=text.match(rx.origin)?.[1]?.trim()||text||null;if(meta.country&&!/india/i.test(meta.country))meta.is_imported=true;}
  return meta;
}
