import { Router } from 'express';
import fs from 'node:fs/promises';
import path from 'node:path';
import multer from 'multer';
import { randomUUID } from 'node:crypto';
import { User, Scan } from './models.js';
import { requireAuth, requireRoles, makeToken, verifyPassword, hashPassword, publicUser } from './auth.js';
import { UPLOAD_DIR, loadRules } from './config.js';
import { extractFields, reparseFieldMetadata } from './extractor.js';
import { evaluateScan } from './ruleEngine.js';
import { recognizeImage, annotateImage } from './ocr.js';
import { pdfReport, excelReport, wordReport } from './reports.js';

export const api=Router();
const asyncRoute=(handler)=>(req,res,next)=>Promise.resolve(handler(req,res,next)).catch(next);
const iso=(value)=>value?new Date(value):null;
const validId=(id)=>/^[0-9a-f]{24}$/i.test(id);
const asUser=(u)=>publicUser(u);
const actionStatuses=['Pending','Warning Issued','Notice Issued','Fine Imposed','Resolved'];
const repeatBrands=async()=>new Set((await Scan.aggregate([
  {$match:{overall_status:'NON-COMPLIANT'}},{$group:{_id:{$toLower:{$ifNull:['$brand','']}},count:{$sum:1}}},{$match:{count:{$gte:2}}},
])).map(x=>x._id));
const scanDetail=async(scan)=>{
  const repeat=await repeatBrands();
  const data=scan.toJSON();
  const withId=(item)=>({...item,id:String(item._id)});
  return {
    ...data,id:String(scan._id),
    images:(data.images||[]).map(withId),
    extracted_fields:(data.extracted_fields||[]).map(withId),
    violations:(data.violations||[]).map(withId),
    audit_logs:(data.audit_logs||[]).map(withId),
    is_repeat_offender:repeat.has(String(scan.brand||'').toLowerCase()),
  };
};
const findScan=async(id)=>{
  if(!validId(id))return null;
  return Scan.findById(id);
};
const canAccess=(scan,user)=>user.role!=='inspector'||String(scan.inspector_id)===String(user._id);
const sendNotFound=(res,label='Scan')=>res.status(404).json({detail:`${label} not found`});
const upload=multer({storage:multer.diskStorage({
  destination:(_req,_file,cb)=>cb(null,UPLOAD_DIR),
  filename:(_req,file,cb)=>{const ext=path.extname(file.originalname).toLowerCase();cb(null,`${randomUUID()}${ext}`);},
}),limits:{fileSize:10*1024*1024},fileFilter:(_req,file,cb)=>{
  const ext=path.extname(file.originalname).toLowerCase();
  if(!['.jpg','.jpeg','.png','.webp'].includes(ext))return cb(new Error(`Unsupported file type '${ext}'. Allowed: jpg, jpeg, png, webp`));
  cb(null,true);
}});

api.get('/health',(_req,res)=>res.json({status:'ok',service:'LegalMetro Checker API',database:'MongoDB'}));

api.post('/auth/login',asyncRoute(async(req,res)=>{
  const username=String(req.body.username||'').trim();
  const user=await User.findOne({username}).select('+hashed_password');
  if(!user||!(await verifyPassword(String(req.body.password||''),user.hashed_password)))return res.status(401).json({detail:'Invalid username or password'});
  if(!user.is_active)return res.status(403).json({detail:'Your account has been deactivated. Contact an administrator.'});
  return res.json({access_token:makeToken(user),token_type:'bearer',user:asUser(user)});
}));
api.get('/auth/me',requireAuth,(req,res)=>res.json(asUser(req.user)));

api.get('/rules',requireAuth,(_req,res)=>res.json(loadRules()));

api.get('/admin/users',requireAuth,requireRoles('admin'),asyncRoute(async(_req,res)=>{
  const users=await User.find().sort({created_at:1});res.json(users.map(asUser));
}));
api.post('/admin/users',requireAuth,requireRoles('admin'),asyncRoute(async(req,res)=>{
  const {username,email,full_name,role,password,department}=req.body||{};
  if(!username||!email||!full_name||!password||!['inspector','officer','admin'].includes(role))return res.status(422).json({detail:'Complete all required user fields'});
  const exists=await User.findOne({$or:[{username:String(username).trim()},{email:String(email).trim().toLowerCase()}]});
  if(exists)return res.status(400).json({detail:exists.username===String(username).trim()?'Username already exists':'Email already exists'});
  const user=await User.create({username:String(username).trim(),email:String(email).trim().toLowerCase(),full_name:String(full_name).trim(),role,department:department||'Dept. of Consumer Affairs',hashed_password:await hashPassword(password)});
  res.status(201).json(asUser(user));
}));
api.patch('/admin/users/:userId',requireAuth,requireRoles('admin'),asyncRoute(async(req,res)=>{
  const user=validId(req.params.userId)?await User.findById(req.params.userId):null;
  if(!user)return sendNotFound(res,'User');
  if(String(user._id)===String(req.user._id)&&req.body.is_active===false)return res.status(400).json({detail:'You cannot deactivate your own active admin account'});
  for(const field of ['email','full_name','role','department','is_active'])if(req.body[field]!==undefined)user[field]=req.body[field];
  if(req.body.password)user.hashed_password=await hashPassword(req.body.password);
  try{await user.save();}catch(e){if(e.code===11000)return res.status(400).json({detail:'Email or username already in use'});throw e;}
  res.json(asUser(user));
}));

api.get('/dashboard/stats',requireAuth,requireRoles('officer','admin'),asyncRoute(async(_req,res)=>{
  const scans=await Scan.find().sort({created_at:-1}).lean();
  const total=scans.length, compliant=scans.filter(s=>s.overall_status==='COMPLIANT').length, non=scans.filter(s=>s.overall_status==='NON-COMPLIANT').length, review=scans.filter(s=>s.overall_status==='NEEDS REVIEW').length;
  const countBy=(items,key,label)=>{const m=new Map();for(const item of items)for(const v of item.violations||[]){const k=key(item,v);m.set(k,(m.get(k)||0)+1);}return [...m].map(([name,count])=>({[label]:name,count})).sort((a,b)=>b.count-a.count);};
  const byViolation=new Map(),byCategory=new Map(),byState=new Map(),byBrand=new Map(),stateScans=new Map(),trend=new Map();
  const inc=(m,k,n=1)=>m.set(k,(m.get(k)||0)+n);
  for(const s of scans){const state=s.location_state||'Unknown';inc(stateScans,state);const month=new Date(s.created_at).toISOString().slice(0,7);if(!trend.has(month))trend.set(month,{period:month,total:0,compliant:0,non_compliant:0,needs_review:0});const t=trend.get(month);t.total++;t[s.overall_status==='COMPLIANT'?'compliant':s.overall_status==='NON-COMPLIANT'?'non_compliant':'needs_review']++;
    for(const v of s.violations||[]){inc(byViolation,v.rule_name||v.rule_id);inc(byCategory,String(s.category||'other').replace(/^./,x=>x.toUpperCase()));inc(byState,state);}
    if(s.overall_status==='NON-COMPLIANT')inc(byBrand,s.brand||'Unknown');
  }
  const top=(m,field,n=10)=>[...m].sort((a,b)=>b[1]-a[1]).slice(0,n).map(([name,count])=>({[field]:name,[field==='name'?'count':`${field==='category'?'violations':field==='brand'?'non_compliant_scans':'violations'}`]:count}));
  let brandRepeat=[...byBrand].filter(([,n])=>n>=2).sort((a,b)=>b[1]-a[1]);if(!brandRepeat.length)brandRepeat=[...byBrand].sort((a,b)=>b[1]-a[1]).slice(0,6);
  const stateViolations=[...byState].sort((a,b)=>b[1]-a[1]).slice(0,10).map(([state,violations])=>({state,violations,scans:stateScans.get(state)||0}));
  const complianceTrend=[...trend.values()].sort((a,b)=>a.period.localeCompare(b.period)).map(t=>({...t,compliance_rate:t.total?Math.round(t.compliant/t.total*1000)/10:0}));
  res.json({kpis:{total_scans:total,compliant_count:compliant,non_compliant_count:non,needs_review_count:review,compliant_pct:total?Math.round(compliant/total*1000)/10:0,non_compliant_pct:total?Math.round(non/total*1000)/10:0,pending_actions:scans.filter(s=>(s.overall_status==='NON-COMPLIANT'&&s.action_status==='Pending')||s.overall_status==='NEEDS REVIEW').length},top_violations:top(byViolation,'name',8),compliance_trend:complianceTrend,status_split:[{name:'COMPLIANT',value:compliant},{name:'NON-COMPLIANT',value:non},{name:'NEEDS REVIEW',value:review}],category_violations:top(byCategory,'category'),brand_repeat_offenders:brandRepeat.map(([brand,non_compliant_scans])=>({brand,non_compliant_scans})),state_violations:stateViolations,recent_inspections:scans.slice(0,12).map(s=>({id:String(s._id),product_name:s.product_name,brand:s.brand,category:s.category,location_state:s.location_state,overall_status:s.overall_status,compliance_score:s.compliance_score,action_status:s.action_status,violations_count:(s.violations||[]).length,inspector_name:s.inspector_name,created_at:s.created_at}))});
}));

api.post('/scans',requireAuth,requireRoles('inspector','admin'),upload.array('files',12),asyncRoute(async(req,res)=>{
  if(!req.files?.length)return res.status(400).json({detail:'At least one label image is required'});
  const {product_name,brand,category='other',batch_no,location_state,real_pack_width_mm,notes}=req.body;
  if(!product_name?.trim()||!brand?.trim()||!location_state?.trim())return res.status(422).json({detail:'Product name, brand, and state are required'});
  if(!['food','cosmetic','electronics','other'].includes(category))return res.status(400).json({detail:'Invalid category. Must be food, cosmetic, electronics, or other'});
  let panels=[];try{panels=JSON.parse(req.body.panel_types||'[]');}catch{}
  const principal=Number(req.body.principal_index||0),imageRecords=[],ocrRecords=[],allText=[];let wordCount=0;
  for(let idx=0;idx<req.files.length;idx++){
    const file=req.files[idx],panel=panels[idx]|| (idx===principal?'front':'other'),isPdp=idx===principal||panel==='front';
    const buffer=await fs.readFile(file.path);const ocr=await recognizeImage(buffer);
    const image={file_path:file.path,original_filename:file.originalname,panel_type:panel,is_principal_display_panel:isPdp,width_px:ocr.width_px,height_px:ocr.height_px,contrast_score:ocr.contrast_score,ocr_lines:{lines:ocr.lines,blocks:ocr.blocks}};
    imageRecords.push(image);wordCount+=ocr.words.length;if(ocr.full_text)allText.push(ocr.full_text);
    ocrRecords.push({image_id:null,panel_type:panel,is_principal_display_panel:isPdp,width_px:ocr.width_px,lines:ocr.lines,blocks:ocr.blocks,full_text:ocr.full_text});
  }
  const scan=new Scan({inspector_id:String(req.user._id),inspector_name:req.user.full_name,product_name:product_name.trim(),brand:brand.trim(),category,batch_no:batch_no?.trim()||null,location_state:location_state.trim(),real_pack_width_mm:real_pack_width_mm?Number(real_pack_width_mm):null,is_width_estimated:!real_pack_width_mm||Number(real_pack_width_mm)<=0,notes:notes?.trim()||null,overall_status:'NEEDS REVIEW',compliance_score:0,action_status:'Pending',images:imageRecords});
  ocrRecords.forEach((r,i)=>r.image_id=String(scan.images[i]._id));
  const fields=extractFields(ocrRecords);scan.extracted_fields=fields;
  const evaluated=evaluateScan(fields,scan.images,allText.join('\n'),scan.real_pack_width_mm);
  scan.violations=evaluated.violations;scan.overall_status=evaluated.overall_status;scan.compliance_score=evaluated.compliance_score;scan.font_size_analysis=evaluated.font_size_analysis;
  scan.ocr_raw_summary={total_words:wordCount,engines:['tesseract.js (English + Hindi)'],combined_text:allText.join('\n')};
  scan.audit_logs=[{user_id:String(req.user._id),user_name:req.user.full_name,user_role:req.user.role,action:'SCAN_CREATED',new_status:scan.overall_status,remarks:`Scanned ${scan.images.length} image(s). Score: ${scan.compliance_score}/100.`}];
  await scan.save();res.status(201).json(await scanDetail(scan));
}));

api.get('/scans',requireAuth,asyncRoute(async(req,res)=>{
  const q={};if(req.user.role==='inspector')q.inspector_id=String(req.user._id);else if(req.query.inspector_id)q.inspector_id=String(req.query.inspector_id);
  for(const [param,field] of [['product_name','product_name'],['brand','brand']])if(req.query[param])q[field]={$regex:String(req.query[param]).trim().replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),$options:'i'};
  if(req.query.category)q.category=String(req.query.category).toLowerCase();if(req.query.status)q.overall_status=String(req.query.status).toUpperCase();if(req.query.action_status)q.action_status=String(req.query.action_status);
  if(req.query.date_from||req.query.date_to){q.created_at={};if(req.query.date_from&&!Number.isNaN(Date.parse(req.query.date_from)))q.created_at.$gte=new Date(req.query.date_from);if(req.query.date_to&&!Number.isNaN(Date.parse(req.query.date_to))){const end=new Date(req.query.date_to);if(end.getHours()===0&&end.getMinutes()===0)end.setHours(23,59,59,999);q.created_at.$lte=end;}}
  if(req.query.violation_type)q.violations={$elemMatch:{$or:[{rule_id:{$regex:String(req.query.violation_type),$options:'i'}},{rule_name:{$regex:String(req.query.violation_type),$options:'i'}}]}};
  const scans=await Scan.find(q).sort({created_at:-1}).skip(Math.max(0,Number(req.query.offset)||0)).limit(Math.min(500,Math.max(1,Number(req.query.limit)||100))).lean();const repeats=await repeatBrands();
  res.json(scans.map(s=>({id:String(s._id),inspector_id:s.inspector_id,inspector_name:s.inspector_name,product_name:s.product_name,brand:s.brand,category:s.category,batch_no:s.batch_no||null,location_state:s.location_state,real_pack_width_mm:s.real_pack_width_mm??null,is_width_estimated:s.is_width_estimated,overall_status:s.overall_status,compliance_score:s.compliance_score,action_status:s.action_status,violations_count:s.violations?.length||0,critical_count:(s.violations||[]).filter(v=>v.severity==='critical').length,needs_manual_verify_count:(s.extracted_fields||[]).filter(f=>f.needs_manual_verify&&!f.is_manually_verified).length,is_repeat_offender:repeats.has(String(s.brand||'').toLowerCase()),created_at:s.created_at,updated_at:s.updated_at})));
}));

api.get('/scans/images/:imageId/raw',asyncRoute(async(req,res)=>{
  const scan=await Scan.findOne({'images._id':req.params.imageId});if(!scan)return sendNotFound(res,'Image');
  const image=scan.images.id(req.params.imageId);try{await fs.access(image.file_path);}catch{return res.status(404).json({detail:'Image file missing on disk'});}
  res.type(path.extname(image.file_path)).sendFile(path.resolve(image.file_path));
}));
api.get('/scans/images/:imageId/annotated',requireAuth,asyncRoute(async(req,res)=>{
  const scan=await Scan.findOne({'images._id':req.params.imageId});if(!scan)return sendNotFound(res,'Image');if(!canAccess(scan,req.user))return res.status(403).json({detail:'Inspectors can only access their own scans'});
  const image=scan.images.id(req.params.imageId);const output=await annotateImage(image.file_path,scan);if(!output)return sendNotFound(res,'Image');res.type('image/png').send(output);
}));

api.get('/scans/:scanId',requireAuth,asyncRoute(async(req,res)=>{const scan=await findScan(req.params.scanId);if(!scan)return sendNotFound(res);if(!canAccess(scan,req.user))return res.status(403).json({detail:'Inspectors can only access their own scans'});res.json(await scanDetail(scan));}));
api.patch('/scans/:scanId/revalidate',requireAuth,requireRoles('inspector','admin'),asyncRoute(async(req,res)=>{
  const scan=await findScan(req.params.scanId);if(!scan)return sendNotFound(res);if(!canAccess(scan,req.user))return res.status(403).json({detail:'Inspectors can only access their own scans'});
  const before=scan.overall_status;if(Number(req.body.real_pack_width_mm)>0){scan.real_pack_width_mm=Number(req.body.real_pack_width_mm);scan.is_width_estimated=false;}if(req.body.notes!==undefined)scan.notes=req.body.notes;
  const edits=new Map((req.body.fields||[]).map(f=>[f.field_name,f]));const changed=[];
  scan.extracted_fields.forEach(f=>{const edit=edits.get(f.field_name);if(!edit)return;f.edited_value=edit.value==null?null:String(edit.value).trim();f.extra_meta=reparseFieldMetadata(f.field_name,f.edited_value,f.extra_meta);if(edit.mark_verified){f.is_manually_verified=true;f.needs_manual_verify=false;}changed.push(f.field_name);});
  const evaled=evaluateScan(scan.extracted_fields,scan.images,scan.ocr_raw_summary?.combined_text||'',scan.real_pack_width_mm);scan.violations=evaled.violations;scan.overall_status=evaled.overall_status;scan.compliance_score=evaled.compliance_score;scan.font_size_analysis=evaled.font_size_analysis;
  scan.audit_logs.push({user_id:String(req.user._id),user_name:req.user.full_name,user_role:req.user.role,action:'REVALIDATED',previous_status:before,new_status:scan.overall_status,remarks:`Manually verified/edited fields: ${changed.join(', ')||'none'}. New score: ${scan.compliance_score}/100.`});
  await scan.save();res.json(await scanDetail(scan));
}));
api.post('/scans/:scanId/action',requireAuth,requireRoles('officer','admin'),asyncRoute(async(req,res)=>{
  const scan=await findScan(req.params.scanId);if(!scan)return sendNotFound(res);const next=req.body.action_status;if(!actionStatuses.includes(next))return res.status(422).json({detail:'Invalid action status'});
  const previous=scan.action_status;scan.action_status=next;scan.action_remarks=req.body.remarks||null;scan.audit_logs.push({user_id:String(req.user._id),user_name:req.user.full_name,user_role:req.user.role,action:'ACTION_STATUS_UPDATED',previous_status:previous,new_status:next,remarks:req.body.remarks||`Action status updated to ${next}`});await scan.save();res.json(await scanDetail(scan));
}));
api.get('/scans/:scanId/history',requireAuth,asyncRoute(async(req,res)=>{
  const scan=await findScan(req.params.scanId);if(!scan)return sendNotFound(res);if(!canAccess(scan,req.user))return res.status(403).json({detail:'Inspectors can only access their own scans'});
  const q={$or:[{brand:{$regex:`^${String(scan.brand).replace(/[.*+?^${}()|[\]\\]/g,'\\$&')}$`,$options:'i'}},{product_name:{$regex:`^${String(scan.product_name).replace(/[.*+?^${}()|[\]\\]/g,'\\$&')}$`,$options:'i'}}]};if(req.user.role==='inspector')q.inspector_id=String(req.user._id);
  const related=await Scan.find(q).sort({created_at:-1}).limit(30).lean();const brandNon=related.filter(s=>s.brand?.toLowerCase()===scan.brand.toLowerCase()&&s.overall_status==='NON-COMPLIANT').length;
  res.json({brand:scan.brand,product_name:scan.product_name,total_brand_scans:related.filter(s=>s.brand?.toLowerCase()===scan.brand.toLowerCase()).length,brand_non_compliant_count:brandNon,is_repeat_offender:brandNon>=2,history:related.map(s=>({id:String(s._id),product_name:s.product_name,brand:s.brand,location_state:s.location_state,overall_status:s.overall_status,compliance_score:s.compliance_score,action_status:s.action_status,violations_count:s.violations?.length||0,created_at:s.created_at,is_current:String(s._id)===String(scan._id)}))});
}));

api.get('/scans/:scanId/report/:format',requireAuth,asyncRoute(async(req,res)=>{
  const scan=await findScan(req.params.scanId);if(!scan)return sendNotFound(res);if(!canAccess(scan,req.user))return res.status(403).json({detail:'Inspectors can only access their own scans'});
  const fmt=req.params.format.toLowerCase();let data,type,ext;
  if(fmt==='pdf'){data=await pdfReport(scan);type='application/pdf';ext='pdf';}
  else if(['xlsx','excel'].includes(fmt)){data=await excelReport(scan);type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';ext='xlsx';}
  else if(['docx','word'].includes(fmt)){data=await wordReport(scan);type='application/vnd.openxmlformats-officedocument.wordprocessingml.document';ext='docx';}
  else return res.status(400).json({detail:'Format must be pdf, xlsx, or docx'});
  res.setHeader('Content-Disposition',`attachment; filename="legalmetro_scan_${scan.id}.${ext}"`);res.type(type).send(data);
}));
api.get('/scans/:scanId/notice/:format',requireAuth,requireRoles('officer','admin'),asyncRoute(async(req,res)=>{
  const scan=await findScan(req.params.scanId);if(!scan)return sendNotFound(res);const fmt=req.params.format.toLowerCase();let data,type,ext;
  if(fmt==='pdf'){data=await pdfReport(scan,'Draft Enforcement Notice');type='application/pdf';ext='pdf';}
  else if(['docx','word'].includes(fmt)){data=await wordReport(scan,'Draft Enforcement Notice');type='application/vnd.openxmlformats-officedocument.wordprocessingml.document';ext='docx';}
  else return res.status(400).json({detail:'Notice format must be pdf or docx'});
  res.setHeader('Content-Disposition',`attachment; filename="draft_notice_scan_${scan.id}.${ext}"`);res.type(type).send(data);
}));

api.use((err,_req,res,_next)=>{
  if(err instanceof multer.MulterError)return res.status(400).json({detail:err.code==='LIMIT_FILE_SIZE'?'Each image must be 10 MB or smaller':err.message});
  if(String(err.message||'').startsWith('Unsupported file type'))return res.status(400).json({detail:err.message});
  const status=err.status||err.statusCode||500;
  res.status(status).json({detail:status>=500?(process.env.NODE_ENV==='production'?'Server error':err.message):err.message});
});
