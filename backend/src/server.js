import 'dotenv/config';
import express from 'express';
import cors from 'cors';
import mongoose from 'mongoose';
import { PORT, MONGODB_URI, CORS_ORIGINS, UPLOAD_DIR } from './config.js';
import { User } from './models.js';
import { seedDatabase } from './seed.js';
import { api } from './routes.js';

const app=express();
app.disable('x-powered-by');
app.use(cors({origin:(origin,cb)=>!origin||CORS_ORIGINS.includes(origin)?cb(null,true):cb(new Error('Origin is not allowed by CORS')),credentials:true}));
app.use(express.json({limit:'1mb'}));
app.use(express.urlencoded({extended:true,limit:'1mb'}));
app.use('/uploads',express.static(UPLOAD_DIR));
app.use('/api',api);
app.use((_req,res)=>res.status(404).json({detail:'Route not found'}));
app.use((err,_req,res,_next)=>{
  if(res.headersSent)return;
  const status=err.status||err.statusCode||500;
  res.status(status).json({detail:status>=500?(process.env.NODE_ENV==='production'?'Server error':err.message):err.message});
});

try{
  await mongoose.connect(MONGODB_URI,{serverSelectionTimeoutMS:8000});
  await Promise.all([User.init()]);
  await seedDatabase();
  app.listen(PORT,'0.0.0.0',()=>console.log(`LegalMetro MERN API listening on http://localhost:${PORT}`));
}catch(error){
  console.error('Could not start LegalMetro API:',error.message);
  console.error('Start MongoDB or set MONGODB_URI, then run npm run dev again.');
  process.exitCode=1;
}
