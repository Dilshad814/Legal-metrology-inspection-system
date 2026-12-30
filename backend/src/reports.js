import PDFDocument from 'pdfkit';
import ExcelJS from 'exceljs';
import { Document, Packer, Paragraph, HeadingLevel, Table, TableRow, TableCell, WidthType } from 'docx';

const d=(v)=>v?new Date(v).toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'}):'—';
const fieldValue=(f)=>f.edited_value??f.extracted_value??'Not detected';
const reportRows=(scan)=>[
  ['Product',scan.product_name],['Brand',scan.brand],['Category',scan.category],['Batch no.',scan.batch_no||'—'],
  ['Location',scan.location_state],['Inspector',scan.inspector_name||'—'],['Inspection date',d(scan.created_at)],
  ['Status',scan.overall_status],['Score',`${scan.compliance_score}/100`],['Enforcement action',scan.action_status],
];

export function pdfReport(scan,title='LegalMetro Checker — Inspection Report'){
  return new Promise((resolve,reject)=>{
    const doc=new PDFDocument({size:'A4',margin:48,info:{Title:title}}),chunks=[];
    doc.on('data',c=>chunks.push(c));doc.on('end',()=>resolve(Buffer.concat(chunks)));doc.on('error',reject);
    doc.fontSize(10).fillColor('#475569').text('Department of Consumer Affairs, Government of India');
    doc.moveDown(.4).fontSize(18).fillColor('#0f172a').text(`${title} #${scan.id}`);
    doc.moveDown(.4).fontSize(11).fillColor('#1e3a8a').text(`${scan.overall_status}  •  Compliance score ${scan.compliance_score}/100  •  ${scan.action_status}`);
    doc.moveDown().fontSize(13).fillColor('#0f172a').text('Inspection details');
    for(const [k,v] of reportRows(scan))doc.fontSize(10).fillColor('#334155').text(`${k}: ${v}`);
    doc.moveDown().fontSize(13).fillColor('#0f172a').text('Extracted declarations');
    for(const f of scan.extracted_fields||[])doc.fontSize(9).fillColor('#334155').text(`${f.display_label}: ${fieldValue(f)}${f.confidence!=null?` (confidence ${Math.round(f.confidence*100)}%)`:''}`);
    doc.moveDown().fontSize(13).fillColor('#0f172a').text('Findings');
    if(!(scan.violations||[]).length)doc.fontSize(9).fillColor('#334155').text('No rule flags were generated.');
    for(const v of scan.violations||[])doc.fontSize(9).fillColor('#334155').text(`${v.severity.toUpperCase()} — ${v.rule_name} (${v.legal_reference})\n${v.explanation}\nSuggested action: ${v.remediation||'Review declaration.'}`,{paragraphGap:6});
    if(scan.notes)doc.moveDown().fontSize(10).text(`Inspector notes: ${scan.notes}`);
    doc.moveDown().fontSize(8).fillColor('#64748b').text('Automated decision support only. Findings require review by an enforcement officer.');
    doc.end();
  });
}

export async function excelReport(scan){
  const workbook=new ExcelJS.Workbook(),sheet=workbook.addWorksheet('Inspection');
  sheet.addRow(['LegalMetro Checker — Inspection Report']);sheet.addRow(['Inspection ID',scan.id]);
  reportRows(scan).forEach(row=>sheet.addRow(row));sheet.addRow([]);sheet.addRow(['Extracted declarations']);
  sheet.addRow(['Field','Value','Confidence','Verified']);
  for(const f of scan.extracted_fields||[])sheet.addRow([f.display_label,fieldValue(f),f.confidence,!!f.is_manually_verified]);
  sheet.addRow([]);sheet.addRow(['Violations']);sheet.addRow(['Severity','Rule','Legal reference','Finding','Remediation']);
  for(const v of scan.violations||[])sheet.addRow([v.severity,v.rule_name,v.legal_reference,v.explanation,v.remediation||'']);
  sheet.columns=[{width:26},{width:52},{width:20},{width:20},{width:52}];
  sheet.getRow(1).font={bold:true,size:16,color:{argb:'FF0F172A'}};
  for(const row of [sheet.getRow(1),sheet.getRow(7),sheet.getRow(15)])row.font={bold:true};
  return Buffer.from(await workbook.xlsx.writeBuffer());
}

export async function wordReport(scan,title='LegalMetro Checker — Inspection Report'){
  const children=[new Paragraph({text:`${title} #${scan.id}`,heading:HeadingLevel.TITLE}),new Paragraph(`Status: ${scan.overall_status} | Score: ${scan.compliance_score}/100 | Action: ${scan.action_status}`),new Paragraph({text:'Inspection details',heading:HeadingLevel.HEADING_1})];
  for(const [k,v] of reportRows(scan))children.push(new Paragraph(`${k}: ${v}`));
  children.push(new Paragraph({text:'Extracted declarations',heading:HeadingLevel.HEADING_1}));
  const fields=[new TableRow({children:['Field','Value','Confidence'].map(text=>new TableCell({children:[new Paragraph({text,bold:true})]}))}),...(scan.extracted_fields||[]).map(f=>new TableRow({children:[f.display_label,fieldValue(f),`${Math.round((f.confidence||0)*100)}%`].map(text=>new TableCell({children:[new Paragraph(String(text))]}))}))];
  children.push(new Table({rows:fields,width:{size:100,type:WidthType.PERCENTAGE}}));
  children.push(new Paragraph({text:'Findings',heading:HeadingLevel.HEADING_1}));
  for(const v of scan.violations||[])children.push(new Paragraph(`${v.severity.toUpperCase()} — ${v.rule_name} (${v.legal_reference})\n${v.explanation}\nSuggested action: ${v.remediation||'Review declaration.'}`));
  children.push(new Paragraph('Automated decision support only. Findings require review by an enforcement officer.'));
  return Packer.toBuffer(new Document({sections:[{children}]}));
}
