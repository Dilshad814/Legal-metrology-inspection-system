import sharp from 'sharp';
import { createWorker } from 'tesseract.js';

let workerPromise;
async function getWorker(){
  if(!workerPromise) workerPromise=createWorker(['eng','hin'],1,{logger:()=>{}});
  return workerPromise;
}

export async function recognizeImage(buffer){
  const meta=await sharp(buffer).rotate().metadata();
  const processed=await sharp(buffer).rotate().greyscale().normalize().png().toBuffer();
  const stats=await sharp(processed).stats();
  const channels=stats.channels||[];
  const luma=channels[0]||{mean:128,stdev:0};
  let result;
  try { result=await (await getWorker()).recognize(processed); }
  catch(error){
    workerPromise=null;
    throw new Error(`OCR could not read this image: ${error.message}`);
  }
  const words=(result.data.words||[]).map(w=>({text:w.text,confidence:Number(w.confidence||0)/100,bbox:{x:w.bbox.x0,y:w.bbox.y0,w:w.bbox.x1-w.bbox.x0,h:w.bbox.y1-w.bbox.y0}}));
  const lines=(result.data.lines||[]).map(line=>({text:line.text,confidence:Number(line.confidence||0)/100,bbox:{x:line.bbox.x0,y:line.bbox.y0,w:line.bbox.x1-line.bbox.x0,h:line.bbox.y1-line.bbox.y0}}));
  return {full_text:result.data.text||'',words,lines,blocks:(result.data.blocks||[]).map(b=>({text:b.text,confidence:Number(b.confidence||0)/100,bbox:{x:b.bbox.x0,y:b.bbox.y0,w:b.bbox.x1-b.bbox.x0,h:b.bbox.y1-b.bbox.y0}})),width_px:meta.width||0,height_px:meta.height||0,contrast_score:Math.round((luma.stdev||0)*100)/100,ocr_engine:'tesseract.js (English + Hindi)',preprocessed_buffer:processed};
}

export async function annotateImage(imagePath, scan){
  const image=scan.images.find(i=>String(i.file_path)===imagePath); if(!image)return null;
  const fields=scan.extracted_fields.filter(f=>String(f.image_id)===String(image._id)&&f.bbox);
  const width=image.width_px||800;
  const overlays=fields.map(f=>{const b=f.bbox||{},color=scan.violations.some(v=>v.field_name===f.field_name)?'#dc2626':f.needs_manual_verify&&!f.is_manually_verified?'#d97706':'#16a34a';return `<g><rect x="${b.x||0}" y="${b.y||0}" width="${b.w||1}" height="${b.h||1}" fill="none" stroke="${color}" stroke-width="3"/><text x="${b.x||0}" y="${Math.max(16,(b.y||0)-4)}" fill="${color}" font-size="14">${f.field_name}</text></g>`;}).join('');
  const height=image.height_px||560;
  const svg=Buffer.from(`<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" xmlns="http://www.w3.org/2000/svg">${overlays}</svg>`);
  return sharp(imagePath).composite([{input:svg}]).png().toBuffer();
}
