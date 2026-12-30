import { loadRules } from './config.js';

const effective = (field) => String(field?.edited_value ?? field?.extracted_value ?? '').trim() || null;
const escapeRegex = (value) => String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

export function evaluateScan(fields, images, allText, realWidth = null) {
  const { config={}, rules=[] } = loadRules();
  const fmap=Object.fromEntries(fields.map(f=>[f.field_name,f]));
  const lowConf=Number(config.low_confidence_threshold||0.7), lowContrast=Number(config.low_contrast_threshold||35);
  const standard=new Set(config.standard_si_units||['g','kg','ml','l','pcs']);
  const importedKeys=config.imported_keywords||[];
  const imported=importedKeys.some(k=>(allText||'').toLowerCase().includes(k.toLowerCase()))||!!fmap.country_of_origin?.extra_meta?.is_imported;
  const nf=fmap.net_quantity, nmeta=nf?.extra_meta||{}, qty=Number(nmeta.numeric_value), unit=(nmeta.unit_normalized||'').toLowerCase();
  let min=Number(config.font_size_thresholds?.default_min_height_mm||2), pack='Standard Pack';
  const qtyBase=['kg','l'].includes(unit)?qty*1000:['g','ml'].includes(unit)?qty:null;
  if(unit==='pcs'){min=Number(config.font_size_thresholds?.pcs_min_height_mm||min);pack='Count-based Pack (pcs)';}
  else if(qtyBase!==null){for(const tier of config.font_size_thresholds?.by_pack_size||[]){if(qtyBase<=Number(tier.max_qty_g_or_ml)){min=Number(tier.min_height_mm);pack=tier.label;break;}}}
  const isEstimated=!realWidth||realWidth<=0, width=Number(realWidth||config.default_pack_width_mm||120);
  const netImage=images.find(i=>String(i._id||i.id)===String(nf?.image_id))||images[0];
  const height=nmeta.bbox_height_px||nf?.bbox?.h||null, imageWidth=nmeta.image_width_px||netImage?.width_px||null;
  const mm=height&&imageWidth?Math.round(height*width/imageWidth*100)/100:null;
  const font={measured_height_px:height,image_width_px:imageWidth,estimated_height_mm:mm,min_required_mm:min,pack_width_mm_used:width,is_width_estimated:isEstimated,estimation_note:isEstimated?config.default_pack_width_note:'Measured using user-provided real pack width.',pack_size_label:pack,passed:mm===null?null:mm>=min};
  const violations=[];
  for(const rule of rules){
    const field=rule.field?fmap[rule.field]:null, value=effective(field), meta=field?.extra_meta||{};
    let violated=false, explanation=rule.description||'', image_id=field?.image_id||null,bbox=field?.bbox||null;
    switch(rule.check_type){
      case 'required': if(!value){violated=true;explanation+=` (Declaration '${rule.field}' was not detected on any panel.)`;} break;
      case 'conditional_required_imported': if(imported&&!value){violated=true;explanation+=' (Import indicators were found, but Country of Origin is missing.)';} break;
      case 'pin_code_regex': if(value&&!new RegExp(rule.pattern||'\\b[1-9][0-9]{5}\\b').test(value)){violated=true;explanation+=` (Extracted address: '${value}' lacks a 6-digit PIN code.)`;} break;
      case 'standard_unit': if(value&&((meta.unit_raw&&(!standard.has(meta.unit_raw.replace(/\.$/,''))||meta.is_standard_unit===false)||!meta.numeric_value))){violated=true;explanation+=` (Found non-standard unit '${meta.unit_raw||''}' in '${value}'.)`;} break;
      case 'date_validity': if(value&&!meta.is_valid_date){violated=true;explanation+=` (Extracted date '${value}' is incomplete or invalid.)`;} break;
      case 'consumer_care_contact': if(value&&!(meta.has_phone&&meta.has_email)){violated=true;explanation+=` (Missing: ${[!meta.has_phone?'telephone number':null,!meta.has_email?'email address':null].filter(Boolean).join(', ')}.)`;} break;
      case 'mrp_inclusive_taxes': if(value&&!meta.has_inclusive_taxes&&!/(incl\.?|inclusive)\s*(of)?\s*all\s*tax(es)?/i.test(value)){violated=true;explanation+=` (MRP '${value}' does not state 'Inclusive of all taxes'.)`;} break;
      case 'conflicting_mrp': if((meta.all_mrps||[]).map(Number).filter(Number.isFinite).filter((v,i,a)=>a.indexOf(v)===i).length>1){violated=true;explanation+=' (Conflicting MRP values detected.)';} break;
      case 'misleading_phrases': {const text=[allText||'',...fields.map(effective)].join('\n').toLowerCase();const found=(config.misleading_phrases||[]).filter(p=>new RegExp(`\\b${escapeRegex(p)}\\b`,'i').test(text));if(found.length){violated=true;explanation+=` (Detected phrase(s): ${found.join(', ')}.)`;}break;}
      case 'pdp_placement': if(value&&images.some(i=>i.is_principal_display_panel)&&field?.panel_type&&field.panel_type!=='front'&&!meta.is_pdp){violated=true;explanation+=` (Currently detected on '${field.panel_type}' panel instead of the Principal Display Panel.)`;} break;
      case 'font_height': if(value&&font.passed===false){violated=true;explanation+=` (Measured height ${mm} mm < required ${min} mm for ${pack}.${isEstimated?' [ESTIMATE - pack width assumed 120mm]':''})`;} break;
      case 'low_ocr_confidence': {const low=fields.filter(f=>effective(f)&&!f.is_manually_verified&&Number(f.confidence||0)<lowConf).map(f=>f.display_label);if(low.length){violated=true;explanation+=` (Low-confidence fields below ${lowConf.toFixed(2)}: ${low.join(', ')}.)`;}break;}
      case 'low_contrast': {const low=images.filter(i=>i.contrast_score!=null&&Number(i.contrast_score)<lowContrast);if(low.length){violated=true;image_id=low[0]._id||low[0].id;explanation+=` (Contrast score below ${lowContrast}: ${low.map(i=>`${i.panel_type||'image'} (${i.contrast_score})`).join(', ')}.)`;}break;}
    }
    if(violated)violations.push({rule_id:rule.id,rule_name:rule.name,severity:rule.severity,legal_reference:rule.legal_reference,field_name:rule.field||null,explanation,remediation:rule.remediation||null,image_id,bbox});
  }
  const deductions=config.scoring?.deductions||{critical:25,major:15,minor:5};
  const score=Math.max(Number(config.scoring?.min_score||0),Math.min(100,Number(config.scoring?.base_score||100)-violations.reduce((n,v)=>n+Number(deductions[v.severity]||5),0)));
  const serious=violations.some(v=>['critical','major'].includes(v.severity));
  const needsManual=fields.some(f=>!f.is_manually_verified&&(!effective(f)||Number(f.confidence||0)<lowConf)&&(f.field_name!=='country_of_origin'||imported));
  return {violations,font_size_analysis:font,compliance_score:score,overall_status:serious?'NON-COMPLIANT':violations.length||needsManual?'NEEDS REVIEW':'COMPLIANT'};
}
