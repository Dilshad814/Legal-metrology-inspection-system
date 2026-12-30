import path from 'node:path';
import fs from 'node:fs';
import os from 'node:os';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { MongoMemoryServer } from 'mongodb-memory-server';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const binaryDir=path.join(root,'.cache','mongodb-binaries');
// Keep MongoDB's live data outside the project folder. Projects often live in
// OneDrive, where sync/locking can prevent mongod from opening its lock file.
const dataDir=process.env.LEGALMETRO_MONGO_DATA || path.join(process.env.LOCALAPPDATA || os.tmpdir(),'LegalMetroChecker','mongo-data');
fs.mkdirSync(binaryDir,{recursive:true});
fs.mkdirSync(dataDir,{recursive:true});
process.env.MONGOMS_DOWNLOAD_DIR=binaryDir;
process.env.MONGOMS_VERSION=process.env.MONGOMS_VERSION||'7.0.14';

let mongo;
const children=[];
let shuttingDown=false;
async function stop(){
  if(shuttingDown)return;shuttingDown=true;
  for(const child of children)if(child.exitCode===null)child.kill('SIGTERM');
  if(mongo)await mongo.stop();
}
process.on('SIGINT',()=>{void stop().finally(()=>process.exit(0));});
process.on('SIGTERM',()=>{void stop().finally(()=>process.exit(0));});

try{
  console.log('Starting local MongoDB for this project (first run downloads MongoDB 7.0.14)...');
  mongo=await MongoMemoryServer.create({
    binary:{version:process.env.MONGOMS_VERSION,downloadDir:binaryDir},
    instance:{dbPath:dataDir,port:27018},
  });
  const env={...process.env,MONGODB_URI:mongo.getUri('legalmetro'),PORT:process.env.PORT||'8000'};
  const npm=process.platform==='win32'?'npm.cmd':'npm';
  const options={cwd:root,env,stdio:'inherit',shell:process.platform==='win32'};
  children.push(spawn(npm,['--prefix','backend','run','dev'],options));
  children.push(spawn(npm,['--prefix','frontend','run','dev'],options));
  for(const child of children)child.once('exit',(code)=>{if(!shuttingDown){void stop();if(code&&code!==0)process.exitCode=code;}});
  console.log('MongoDB is ready. Waiting for the React UI and Express API...');
}catch(error){
  console.error(`Local startup failed: ${error.message}`);
  console.error('If the MongoDB binary cannot download, allow access to fastdl.mongodb.org and run npm run dev again.');
  await stop();process.exitCode=1;
}
