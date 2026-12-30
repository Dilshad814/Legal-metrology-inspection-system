import path from 'node:path';
import mongoose from 'mongoose';
import { UPLOAD_DIR } from './config.js';
import { hashPassword } from './auth.js';
import { User, Scan } from './models.js';
import { FIELD_LABELS } from './extractor.js';
import { evaluateScan } from './ruleEngine.js';

const demoUsers=[
  {username:'inspector1',email:'inspector1@consumeraffairs.gov.in',full_name:'Rajesh Kumar (Field Inspector)',role:'inspector',department:'Legal Metrology Field Unit — Delhi NCR',password:'Inspector@123'},
  {username:'officer1',email:'officer1@consumeraffairs.gov.in',full_name:'Priya Sharma (Enforcement Officer)',role:'officer',department:'Controller of Legal Metrology — HQ',password:'Officer@123'},
  {username:'admin1',email:'admin1@consumeraffairs.gov.in',full_name:'Dr. Vikram Patel (System Admin)',role:'admin',department:'Dept. of Consumer Affairs — IT & Compliance',password:'Admin@123'},
];
const examples=[
 ['Masala Roasted Peanuts','QuickBite Foods','food','Maharashtra','NON-COMPLIANT','demo_label_non_compliant.png'],
 ['Crunchy Aloo Bhujia','QuickBite Foods','food','Delhi','NON-COMPLIANT','demo_label_non_compliant.png'],
 ['Herbal Face Wash Gel','GlowAura Cosmetics','cosmetic','Karnataka','NEEDS REVIEW','demo_label_needs_review.png'],
 ['Vitamin C Night Serum','GlowAura Cosmetics','cosmetic','Tamil Nadu','COMPLIANT','demo_label_compliant.png'],
 ['USB-C Fast Wall Adapter 25W','VoltEdge Electronics','electronics','Gujarat','NEEDS REVIEW','demo_label_needs_review.png'],
 ['Wireless Bluetooth Earbuds','VoltEdge Electronics','electronics','Uttar Pradesh','COMPLIANT','demo_label_compliant.png'],
 ['Cold Pressed Mustard Oil','DesiSpice Agro','food','West Bengal','NON-COMPLIANT','demo_label_non_compliant.png'],
 ['Organic Basmati Rice','PureHarvest Organics','food','Rajasthan','COMPLIANT','demo_label_compliant.png'],
 ['Aloe Vera Moisturizing Cream','VedaCare Herbals','cosmetic','Telangana','COMPLIANT','demo_label_compliant.png'],
 ['Imported Belgian Dark Chocolate','ChocoLuxe Imports','food','Kerala','NEEDS REVIEW','demo_label_needs_review.png'],
];

export async function seedDatabase(){
  const userIds={};
  for(const entry of demoUsers){
    let user=await User.findOne({username:entry.username});
    if(!user) user=await User.create({...entry,hashed_password:await hashPassword(entry.password)});
    userIds[entry.role]=user;
  }
  if(await Scan.estimatedDocumentCount()>0)return;
  const rules=(await import('./config.js')).loadRules().rules;
  const docs=[];
  for(let i=0;i<examples.length;i++){
    const [product_name,brand,category,location_state,status,file]=examples[i];
    const imageId=new mongoose.Types.ObjectId();
    const fields=[
      ['manufacturer','Mfd. by: '+brand+', Industrial Estate, Pune - 411001',0.91,{x:40,y:275,w:520,h:30}],
      ['net_quantity',i%4===0?'200 gms':'500 g',i%5===0?0.52:0.90,{x:44,y:115,w:220,h:28}],
      ['mrp',i%6===0?null:'MRP Rs. 180.00 (Inclusive of all taxes)',0.91,{x:44,y:168,w:390,h:30}],
      ['mfg_date',i%7===0?null:'Mfg. Date: 08/2026',0.88,{x:44,y:220,w:320,h:28}],
      ['consumer_care',i%8===0?null:'Customer Care: 1800-220-4500 | care@example.in',0.87,{x:44,y:330,w:520,h:28}],
      ['country_of_origin',brand.includes('Imports')?'Country of Origin: Belgium':'Country of Origin: India',0.9,{x:44,y:384,w:260,h:26}],
    ].map(([field_name,extracted_value,confidence,bbox])=>({field_name,display_label:FIELD_LABELS[field_name],extracted_value,confidence,bbox,image_id:String(imageId),panel_type:'front',needs_manual_verify:!extracted_value||confidence<0.7,is_manually_verified:false,extra_meta:{is_pdp:true}}));
    const image={_id:imageId,file_path:path.join(UPLOAD_DIR,file),original_filename:file,panel_type:'front',is_principal_display_panel:true,width_px:800,height_px:560,contrast_score:status==='NEEDS REVIEW'?25:76,ocr_lines:{lines:[],blocks:[]}};
    const text=fields.map(f=>f.extracted_value||'').join('\n');
    const evaluated=evaluateScan(fields,[image],text,null);
    const chosenStatus=status;
    const violations=evaluated.violations.length?evaluated.violations: (status==='NON-COMPLIANT'?[{rule_id:'LM_PRES_001',rule_name:'Missing mandatory declaration',severity:'critical',legal_reference:'Rule 6(1)',field_name:'manufacturer',explanation:'A mandatory declaration may be missing; review the package image.',remediation:'Verify the label and update the declared details.',image_id:String(imageId)}]:[]);
    docs.push({inspector_id:String(userIds.inspector._id),inspector_name:userIds.inspector.full_name,product_name,brand,category,location_state,batch_no:`B-${402+i}`,real_pack_width_mm:null,is_width_estimated:true,overall_status:chosenStatus,compliance_score:chosenStatus==='COMPLIANT'?100:chosenStatus==='NON-COMPLIANT'?62:78,action_status:chosenStatus==='NON-COMPLIANT'&&i%2?'Warning Issued':'Pending',is_demo_seed:true,images:[image],extracted_fields:fields,violations,audit_logs:[{user_id:String(userIds.inspector._id),user_name:userIds.inspector.full_name,user_role:'inspector',action:'SCAN_CREATED',new_status:chosenStatus,remarks:'Seeded sample inspection for demo dashboard.'}]});
  }
  await Scan.insertMany(docs);
}
