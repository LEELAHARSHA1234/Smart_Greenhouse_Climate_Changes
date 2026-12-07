const $=id=>document.getElementById(id);
const J=(u,o)=>fetch(u,o).then(r=>r.json());
const F={N:["Nitrogen (N)",90],P:["Phosphorus (P)",42],K:["Potassium (K)",43],temperature:["Temperature °C",21],humidity:["Humidity %",82],ph:["Soil pH",6.5],rainfall:["Rainfall mm",203]};
$("f").innerHTML=Object.entries(F).map(([k,[n,v]])=>`<div><label for="${k}">${n}</label><input id="${k}" type="number" step="any" value="${v}"></div>`).join("");
const STRAT={
 predictive:"Predictive: looks at how fast the temperature is rising and starts the fan before the limit is crossed.",
 pid:"PID: a classic feedback controller that reacts to the error, its accumulated history and its rate of change.",
 hysteresis:"Hysteresis: switches on above the limit and stays on until the temperature falls 1.5 °C, which avoids rapid on/off cycling.",
 threshold:"Fixed threshold: fan is on whenever the temperature is above the limit. Simple, but it tends to flip often.",
 none:"No control: the fan never runs. This is the baseline that shows what the controllers achieve."};

/* v2.5 independent nodes */
const nodeCrops=window.GREENHOUSE_CONFIG.crops;let nodeStates=[],nodeTimer=null,nodeRunning=false,nodeMinute=360;
function renderNodes(){const grid=$("nodeGrid");grid.innerHTML="";nodeStates.forEach((n,i)=>{grid.insertAdjacentHTML("beforeend",`<article class="node-card"><h3>Node ${i+1}<span id="nodeStatus${i}" class="badge on">ONLINE</span></h3><div class="controls"><div><label>Crop</label><select id="ncrop${i}">${nodeCrops.map(c=>`<option ${c===n.crop?'selected':''}>${c}</option>`).join("")}</select></div><div><label>Controller</label><select id="nctrl${i}"><option value="threshold">Threshold</option><option value="hysteresis" selected>Hysteresis</option><option value="predictive">Predictive</option><option value="pid">PID</option></select></div><div><label>Fault</label><select id="nfault${i}"><option value="none">No fault</option><option value="sensor">Sensor failure</option><option value="disconnect">Node disconnected</option><option value="abnormal">Abnormal reading</option></select></div><div><label>Control</label><select id="nenabled${i}"><option value="1">Automatic</option><option value="0">Off</option></select></div></div><div class="kpis"><div class="kpi"><label>Temperature</label><div class="v" id="nt${i}">–</div></div><div class="kpi"><label>Humidity</label><div class="v" id="nh${i}">–</div></div><div class="kpi"><label>Soil moisture</label><div class="v" id="ns${i}">–</div></div><div class="kpi"><label>Fan / mister</label><div class="v" id="na${i}">–</div></div></div><div class="node-energy">Control: <b id="nmode${i}">Automatic</b> · Energy: <b id="ne${i}">0.000 kWh</b> · Light: <b id="nl${i}">OFF</b></div><p class="note" id="nmsg${i}">Ready</p></article>`);$("ncrop"+i).onchange=async e=>{n.crop=e.target.value;await resetNode(i)};});}
async function resetNode(i){const n=nodeStates[i],p=await J('/api/profile/'+encodeURIComponent(n.crop));n.st={T:p.T0+(i-1)*.8,H:p.H0+(i-1)*2,prev_T:p.T0+(i-1)*.8,fan:false,mist:false,integral_err:0};n.soil=42+i*8;n.energy=0;n.step=0;updateNode(i)}
function updateNode(i){const n=nodeStates[i],s=n.st,f=$("nfault"+i).value,day=nodeMinute%1440>=360&&nodeMinute%1440<1080;$("nodeStatus"+i).textContent=f==='disconnect'?'OFFLINE':f==='none'?'ONLINE':'FAULT';$("nodeStatus"+i).className='badge '+(f==='none'?'on':'off');$("nt"+i).textContent=f==='sensor'?'ERROR':(f==='abnormal'?s.T+18:s.T).toFixed(1)+' °C';$("nh"+i).textContent=s.H.toFixed(0)+' %';$("ns"+i).textContent=n.soil.toFixed(0)+' %';$("na"+i).textContent=(s.fan?'ON':'OFF')+' / '+(s.mist?'ON':'OFF');$("ne"+i).textContent=n.energy.toFixed(3)+' kWh';$("nmode"+i).textContent=$("nenabled"+i).value==="1"?"Automatic":"Off";$("nl"+i).textContent=day?'OFF (daylight)':'ON (night)';$("nmsg"+i).textContent=f==='none'?'Operating normally':f==='sensor'?'Sensor failed; last value held':f==='disconnect'?'Connection lost; control paused':'Abnormal reading flagged'}
async function tickNodes(){if(!nodeRunning)return;let h=nodeMinute%1440/60,day=h>=6&&h<18;$("nodeClock").textContent=String(Math.floor(h)).padStart(2,'0')+':'+String(nodeMinute%60).padStart(2,'0');$("nodeDayMode").textContent=day?'Daylight':'Night';await Promise.all(nodeStates.map(async(n,i)=>{let fault=$("nfault"+i).value;if(fault==='disconnect'||fault==='sensor'){updateNode(i);return}let r=await J('/api/simulate_step',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({step:n.step,...n.st,T:fault==='abnormal'?n.st.T+18:n.st.T,crop:n.crop,strategy:$("nenabled"+i).value==='1'?$("nctrl"+i).value:'none',scenario:$("nodeWeather").value,seed:71+i*29,offset:day?.4:-.6})});if(r.error)return;n.st={T:r.T,H:r.H,prev_T:n.st.T,fan:r.fan,mist:r.mist,integral_err:r.integral_err};n.soil=Math.max(5,Math.min(95,n.soil+(r.mist?.18:-.035)));n.energy+=r.kwh+(!day?.2*5/60:0);n.step++;updateNode(i)}));nodeMinute=(nodeMinute+5)%1440;nodeTimer=setTimeout(tickNodes,Number($("nodeSpeed").value))}
function toggleNodes(){nodeRunning=!nodeRunning;$("nodesToggle").textContent=nodeRunning?'Pause nodes':'Resume nodes';if(nodeRunning)tickNodes();else clearTimeout(nodeTimer)}async function resetNodes(){nodeRunning=false;clearTimeout(nodeTimer);nodeMinute=360;for(let i=0;i<3;i++){await resetNode(i);nodeStates[i].step=72;}$("nodesToggle").textContent='Start nodes';$("nodeClock").textContent='06:00';$("nodeDayMode").textContent='Daylight'}
nodeStates=[0,1,2].map((i)=>({crop:nodeCrops.includes(['rice','maize','tomato'][i])?['rice','maize','tomato'][i]:nodeCrops[i],st:{T:22,H:70,prev_T:22,fan:false,mist:false,integral_err:0},soil:50+i*7,energy:0,step:72}));renderNodes();nodeStates.forEach((_,i)=>resetNode(i));
/* ---------- 1. advisor ---------- */
async function rec(){
 const b={};
 for(const k in F){const v=$(k).value;if(v===""){alert("Enter a value for "+F[k][0]);return}b[k]=parseFloat(v)}
 try{
  const res=await fetch("/api/recommend",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)});
  const d=await res.json();
  if(!res.ok||d.error){alert(d.error||"Could not get a recommendation");return}
  $("r").hidden=false;
  $("top").innerHTML=d.top.map(t=>`<div class="bar"><span style="text-transform:capitalize">${t.crop}</span><div class="tr"><i style="width:${t.p}%"></i></div><span>${t.p}%</span></div>`).join("");
  $("tips").innerHTML=d.tips.map(t=>`<li>${t}</li>`).join("");
 }catch(e){alert("Server error while recommending a crop.")}
}

/* ---------- 2. live simulation ---------- */
let running=false,timer=null,liveStep=0,runId=0,lim={tlo:18,thi:28,hlo:60};
let st={T:22,H:80,prev_T:22,fan:false,mist:false,integral_err:0};
let ok=0,kwh=0,sw=0,peak=-99,chart;
const labels=[...Array(288)].map((_,i)=>i%24?"":(i/12)+"h");
const mk=(label,color,extra={})=>Object.assign({label,data:[],borderColor:color,borderWidth:2,pointRadius:0,tension:.25},extra);
function initChart(){
 if(chart)chart.destroy();
 chart=new Chart($("liveChart"),{type:"line",data:{labels,datasets:[
  mk("Temperature °C","#15803d",{yAxisID:"y"}),
  mk("Lower limit","#94a3b8",{borderDash:[5,4],borderWidth:1,yAxisID:"y"}),
  mk("Upper limit","#94a3b8",{borderDash:[5,4],borderWidth:1,fill:"-1",backgroundColor:"rgba(21,128,61,.08)",yAxisID:"y"}),
  mk("Humidity %","#2563eb",{borderWidth:1.5,yAxisID:"y2"})]},
  options:{animation:false,maintainAspectRatio:false,interaction:{mode:"index",intersect:false},
  plugins:{legend:{position:"bottom",labels:{usePointStyle:true,boxWidth:8}}},
  scales:{y:{title:{display:true,text:"Temperature °C"}},y2:{position:"right",grid:{drawOnChartArea:false},title:{display:true,text:"Humidity %"}},x:{title:{display:true,text:"Hour of day"},grid:{display:false}}}}});
}
async function resetLive(){
 running=false;runId++;clearTimeout(timer);liveStep=0;ok=kwh=sw=0;peak=-99;
 const p=await J("/api/profile/"+$("liveCrop").value);
 lim=p;st={T:p.T0,H:p.H0,prev_T:p.T0,fan:false,mist:false,integral_err:0};
 initChart();
 $("btnPlay").textContent="Start";
 ["dTemp","dHum","dVpd","aTir","aKwh","aSw","aPeak"].forEach(i=>$(i).textContent="–");$("dTime").textContent="00:00";
 setBadge("bFan",false);setBadge("bMist",false);
 $("liveEvents").innerHTML='<li class="note">Simulation reset.</li>';
 $("smsFeed").innerHTML="<div><b>[GSM]</b> Ready.</div>";
}
function setBadge(id,on){const e=$(id);e.textContent=on?"ON":"OFF";e.className="badge "+(on?"on":"off")}
function speak(obj){
 if($("enableVoice").value!=="1"||!("speechSynthesis" in window)||!obj)return;
 const l=$("alertLang").value,msg=obj[l]||obj.en;if(!msg)return;
 speechSynthesis.cancel();
 const u=new SpeechSynthesisUtterance(msg);u.lang={en:"en-IN",hi:"hi-IN",te:"te-IN"}[l];u.rate=.9;
 const v=speechSynthesis.getVoices().find(x=>x.lang.replace("_","-").toLowerCase().startsWith(l));if(v)u.voice=v;
 speechSynthesis.speak(u);
}
function voiceCheck(){
 if(!("speechSynthesis" in window)){$("voiceStatus").textContent="Voice is not supported in this browser.";return}
 const l=$("alertLang").value,has=speechSynthesis.getVoices().some(v=>v.lang.replace("_","-").toLowerCase().startsWith(l));
 $("voiceStatus").textContent=has?"":"No "+({en:"English",hi:"Hindi",te:"Telugu"}[l])+" voice found in this browser. Install one in the OS language settings, or use Chrome/Edge.";
}
function testVoice(){speak({en:"Voice alerts are working.",hi:"वॉइस अलर्ट काम कर रहे हैं।",te:"వాయిస్ అలర్ట్స్ పనిచేస్తున్నాయి."})}
if("speechSynthesis" in window)speechSynthesis.onvoiceschanged=voiceCheck;
$("alertLang").onchange=voiceCheck;

async function stepSim(){
 const my=runId;
 const res=await J("/api/simulate_step",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({
  step:liveStep,...st,crop:$("liveCrop").value,strategy:$("liveStrat").value,scenario:$("liveScenario").value,seed:7,offset:0})});
 if(my!==runId||res.error)return;          // ignore stale or failed responses
 st={T:res.T,H:res.H,prev_T:st.T,fan:res.fan,mist:res.mist,integral_err:res.integral_err};
 const m=liveStep*5;
 $("dTime").textContent=String(Math.floor(m/60)).padStart(2,"0")+":"+String(m%60).padStart(2,"0");
 $("dTemp").textContent=res.T.toFixed(1)+" °C";$("dHum").textContent=res.H.toFixed(0)+" %";$("dVpd").textContent=res.vpd.toFixed(2)+" kPa";
 setBadge("bFan",res.fan);setBadge("bMist",res.mist);
 if(res.sms_alert){const d=document.createElement("div");d.innerHTML="<b>[SMS]</b> "+res.sms_alert;$("smsFeed").prepend(d);speak(res.speech_text)}
 if(res.event){const li=document.createElement("li");li.textContent=res.event;$("liveEvents").prepend(li)}
 ok+=res.in_range?1:0;kwh+=res.kwh;sw+=res.switched?1:0;peak=Math.max(peak,res.T);liveStep++;
 const ds=chart.data.datasets;ds[0].data.push(res.T);ds[1].data.push(res.tlo);ds[2].data.push(res.thi);ds[3].data.push(res.H);
 chart.update();
 $("aTir").textContent=(ok/liveStep*100).toFixed(1)+" %";$("aKwh").textContent=kwh.toFixed(2)+" kWh";$("aSw").textContent=sw;$("aPeak").textContent=peak.toFixed(1)+" °C";
}
async function loop(){
 if(!running)return;
 if(liveStep>=288){running=false;$("btnPlay").textContent="Finished";return}
 await stepSim();
 if(running)timer=setTimeout(loop,parseInt($("simSpeed").value,10));
}
function togglePlay(){
 if(liveStep>=288){return}
 running=!running;$("btnPlay").textContent=running?"Pause":"Resume";
 if(running)loop();else clearTimeout(timer);
}
$("liveCrop").onchange=resetLive;$("liveStrat").onchange=()=>{$("stratInfo").textContent=STRAT[$("liveStrat").value];resetLive()};
$("liveScenario").onchange=resetLive;

/* ---------- 3. batch ---------- */
let bChart;
async function runBatch(){
 const b=$("btnBatch");b.disabled=true;b.textContent="Running… this can take a few seconds";
 try{
  const d=await J("/api/batch_simulate",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});
  $("batchOut").hidden=false;
  const best=d.best,names={none:"No control",threshold:"Threshold",hysteresis:"Hysteresis",predictive:"Predictive",pid:"PID"};
  $("batchBody").innerHTML=Object.entries(d.summary).map(([k,s])=>`<tr class="${k===best.time_in_range?"best":""}"><td><b>${names[k]}</b></td>
   <td>${s.time_in_range_pct_mean}% ± ${s.time_in_range_pct_std}</td><td>${s.energy_kwh_mean} ± ${s.energy_kwh_std}</td><td>${k==="none"?"—":(((d.summary.threshold.energy_kwh_mean-s.energy_kwh_mean)/Math.max(d.summary.threshold.energy_kwh_mean,0.001))*100).toFixed(1)+"%"}</td><td>${s.switch_count_mean} ± ${s.switch_count_std}</td></tr>`).join("");
  $("batchVerdict").innerHTML=`<b>${d.total_runs} simulated days</b> (${d.crops.length} crops × ${d.scenarios.length} scenarios × ${d.seeds.length} seeds × 3 offsets × 5 strategies).
   Best time in range: <b>${names[best.time_in_range]}</b> · energy savings are compared with fixed threshold (baseline ${d.summary.threshold.energy_kwh_mean} kWh/day). Lowest energy: <b>${names[best.energy]}</b> · fewest switches: <b>${names[best.switching]}</b> (controllers only).
   Raw data saved to <code>results/batch_experiment_latest.csv</code>.`;
  const sc=Object.keys(d.by_scenario),cols={none:"#94a3b8",threshold:"#f59e0b",hysteresis:"#2563eb",predictive:"#15803d",pid:"#7c3aed"};
  if(bChart)bChart.destroy();
  bChart=new Chart($("batchChart"),{type:"bar",data:{labels:sc.map(s=>s.replace("_"," ")),
   datasets:Object.keys(names).map(k=>({label:names[k],backgroundColor:cols[k],data:sc.map(s=>d.by_scenario[s][k])}))},
   options:{maintainAspectRatio:false,plugins:{legend:{position:"bottom"}},scales:{y:{min:0,max:100,title:{display:true,text:"Time in range %"}}}}});
 }catch(e){alert("Batch run failed.")}
 b.disabled=false;b.textContent="Run experiment matrix";
}

/* ---------- 4. leaf vision ---------- */
function previewImage(e){
 const f=e.target.files[0];if(!f)return;const r=new FileReader();
 r.onload=x=>{$("pImg").src=x.target.result;$("pImg").style.display="block";$("phText").style.display="none"};r.readAsDataURL(f);
}
async function analyzeLeaf(){
 const fi=$("leafPhoto");if(!fi.files.length){alert("Select a leaf photo first.");return}
 const b=$("btnAnalyze");b.disabled=true;b.textContent="Analyzing…";
 try{
  // Browser canvas performs preliminary colour screening without requiring Pillow on the server.
  const file=fi.files[0];
  if(!/^image\/(jpeg|png|webp)$/.test(file.type)) throw new Error("Choose a JPEG, PNG or WEBP image.");
  if(file.size>8*1024*1024) throw new Error("Image must be smaller than 8 MB.");
  const bitmap=await createImageBitmap(file);
  if(bitmap.width>4096||bitmap.height>4096){bitmap.close();throw new Error("Image dimensions must not exceed 4096 × 4096 pixels.");}
  const canvas=document.createElement("canvas"),scale=Math.min(1,320/Math.max(bitmap.width,bitmap.height));
  canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));
  const ctx=canvas.getContext("2d",{willReadFrequently:true});ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);bitmap.close();
  const px=ctx.getImageData(0,0,canvas.width,canvas.height).data;
  let green=0,yellow=0,brown=0,tissue=0;
  for(let i=0;i<px.length;i+=4){
   const r=px[i]/255,g=px[i+1]/255,bl=px[i+2]/255;
   const max=Math.max(r,g,bl),min=Math.min(r,g,bl),delta=max-min;
   let h=0,s=max===0?0:delta/max,v=max;
   if(delta!==0){if(max===r)h=60*(((g-bl)/delta)%6);else if(max===g)h=60*((bl-r)/delta+2);else h=60*((r-g)/delta+4);}
   if(h<0)h+=360;
   if(s>0.18&&v>0.15){
    if(h>=70&&h<=170){green++;tissue++;}
    else if(h>=38&&h<70&&s>0.35&&v>0.45){yellow++;tissue++;}
    else if(h>=8&&h<38&&s>0.30&&v<0.65){brown++;tissue++;}
   }
  }
  const total=Math.max(1,canvas.width*canvas.height),pct=x=>Number((x/Math.max(tissue,1)*100).toFixed(1));
  const area=Number((tissue/total*100).toFixed(1)),g=pct(green),y=pct(yellow),br=pct(brown);
  const temp=Number(st.T)||24,hum=Math.min(100,Math.max(0,Number(st.H)||75));
  const vpd=0.6108*Math.exp(17.27*temp/(temp+237.3))*(1-hum/100);
  let severity="NORMAL",findings="Most detected colour-pattern pixels are green.",action="Continue routine monitoring. Compare repeat photos under similar lighting.";
  if(area<5){severity="LOW";findings="Too little green/yellow/brown plant-like colour was detected.";action="Retake a close photo of one leaf in daylight against a plain background.";}
  else if(br>10){severity="HIGH";findings=`Brown-colour pattern is about ${br}% of the detected colour-pattern pixels.`;action="Inspect the leaf closely and compare with a clear reference photo. This is not a disease identification.";}
  else if(y>15){severity="MEDIUM";findings=`Yellow-colour pattern is about ${y}% of the detected colour-pattern pixels.`;action="Check watering, light and growing conditions; seek qualified local advice if symptoms persist.";}
  const c=$("diag");c.style.display="block";c.className="diag sev-"+severity;
  $("dgCrop").textContent=$("liveCrop").value;$("dgBadge").textContent=severity+" SCREENING";$("dgBadge").className="badge b-"+severity;
  $("dgFind").textContent=findings;$("dgAct").textContent=action;
  $("dgG").textContent=g+"%";$("dgY").textContent=y+"%";$("dgB").textContent=br+"%";
  $("dgNote").textContent=`Estimated colour-pattern area in frame: ${area}% · VPD: ${vpd.toFixed(2)} kPa. Browser-based colour screening only; lighting, background and leaf age affect results. Not a trained disease detector.`;
 }catch(e){alert(e.message||"Could not read this image in your browser.");}
 b.disabled=false;b.textContent="Analyze health";
}

/* ---------- 5. model ---------- */
J("/api/model").then(m=>{
 $("sAcc").textContent=m.accuracy==null?"n/a":(m.accuracy*100).toFixed(1)+"%";$("sCv").textContent=m.cv_mean==null?"n/a":(m.cv_mean*100).toFixed(1)+"% ±"+(m.cv_std*100).toFixed(1);
 $("sRows").textContent=m.rows.toLocaleString();$("sCrops").textContent=m.crops;
 $("ds").textContent=`${m.rows} records, ${m.crops} crops, from ${m.sources.join(", ")}.`;
 const mx=Math.max(...Object.values(m.importance),1e-9);
 $("imp").innerHTML="<h3>Which readings matter most</h3>"+Object.entries(m.importance).sort((a,b)=>b[1]-a[1]).map(([k,v])=>
  `<div class="bar"><span>${(F[k]||[k])[0]}</span><div class="tr"><i style="width:${(v/mx*100).toFixed(1)}%"></i></div><span>${(v*100).toFixed(1)}%</span></div>`).join("");
}).catch(e=>{$("imp").textContent="Could not load model evidence: "+e.message;});
$("stratInfo").textContent=STRAT.predictive;resetLive();voiceCheck();

/* ---------- Version 3.0 intelligence tools ---------- */
async function v3Post(url, data){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const d=await r.json();if(!r.ok)throw new Error(d.error||'Request failed');return d}
function v3Show(id,html){$(id).innerHTML=html}
async function v3Irrigation(){try{const d=await v3Post('/api/v3/irrigation',{soil_moisture:Number($('v3moist').value),target:Number($('v3target').value),automatic:true});v3Show('v3irrOut',`<b>${d.pump_on?'PUMP ON':'PUMP OFF'}</b><br>${d.message}<br>Estimated water: ${d.estimated_water_litres} L<br><small>${d.note}</small>`)}catch(e){v3Show('v3irrOut',e.message)}}
async function v3Analytics(){try{const nodes=nodeStates.map((n,i)=>({node:`Node ${i+1}`,temperature:n.st.T,humidity:n.st.H,soil_moisture:n.soil,energy_kwh:n.energy}));const d=await v3Post('/api/v3/analytics',{nodes});v3Show('v3analyticsOut',`<b>Best illustrative climate score: ${d.best_node}</b><br>Average temperature: ${d.average_temperature} °C<br>Average humidity: ${d.average_humidity}%<br>Total energy: ${d.total_energy_kwh} kWh<br>${d.nodes.map(n=>`${n.node}: score ${n.climate_score}/100`).join('<br>')}<br><small>${d.note}</small>`)}catch(e){v3Show('v3analyticsOut',e.message)}}
async function v3Anomaly(){try{const d=await v3Post('/api/v3/anomaly',{temperature:Number($('v3temp').value),humidity:Number($('v3hum').value),soil_moisture:Number($('v3soil').value),ph:Number($('v3ph').value),vpd:Number($('v3vpd').value)});v3Show('v3anomalyOut',`<b>${d.status}</b> · score ${d.anomaly_score}<br>${d.message}<br><small>${d.disclaimer}</small>`)}catch(e){v3Show('v3anomalyOut',e.message)}}
async function v3Energy(){try{const d=await v3Post('/api/v3/energy',{solar_kw:Number($('v3solar').value),sun_hours:Number($('v3sun').value),fan_kwh:Number($('v3fan').value),pump_kwh:Number($('v3pump').value),light_kwh:Number($('v3light').value)});v3Show('v3energyOut',`Generated: <b>${d.generated_kwh} kWh</b><br>Consumption: ${d.used_kwh} kWh<br>Surplus: ${d.surplus_kwh} kWh<br>Grid requirement: ${d.grid_required_kwh} kWh<br>Solar coverage: ${d.solar_share_pct}%<br><small>${d.note}</small>`)}catch(e){v3Show('v3energyOut',e.message)}}
async function v3Weather(){try{const d=await v3Post('/api/v3/weather',{temperature:Number($('v3wtemp').value),humidity:Number($('v3whum').value),scenario:$('v3scenario').value});v3Show('v3weatherOut',d.forecast.map(x=>`${x.hour}: ${x.temperature} °C · ${x.humidity}% · ${x.risk}`).join('<br>')+`<br><small>${d.disclaimer}</small>`)}catch(e){v3Show('v3weatherOut',e.message)}}
async function v3Nutrients(){try{const d=await v3Post('/api/v3/nutrients',{N:Number($('v3n').value),P:Number($('v3p').value),K:Number($('v3k').value),ph:Number($('v3nutph').value),ec:Number($('v3ec').value),crop:$('liveCrop').value});v3Show('v3nutOut',d.findings.map(x=>'• '+x).join('<br>')+`<br><b>${d.recommendation}</b><br><small>${d.note}</small>`)}catch(e){v3Show('v3nutOut',e.message)}}
async function v3Disease(){const f=$('v3leaf').files[0];if(!f){v3Show('v3diseaseOut','Please choose a leaf image first.');return}const fd=new FormData();fd.append('image',f);try{const r=await fetch('/api/v3/disease',{method:'POST',body:fd}),d=await r.json();if(!r.ok)throw new Error(d.error||'Detection unavailable');const rows=(d.detections||[]).map(x=>`${x.class_name}: ${x.confidence_pct}% confidence · box ${x.box_xyxy.join(', ')}`).join('<br>');v3Show('v3diseaseOut',`<b>${d.count} object(s) detected</b><br>${rows||'No objects detected above the confidence threshold.'}<br><small>${d.note}</small>`)}catch(e){v3Show('v3diseaseOut',e.message)}}


/* Secure, continuous irrigation simulation. It reads the selected simulated node only. */
let v3IrrTimer = null;
function v3RenderIrrHistory(history, total) {
  $('v3irrTotal').textContent = `Total water used: ${Number(total||0).toFixed(3)} L`;
  $('v3irrHistory').innerHTML = '<b>Recent irrigation history</b><br>' +
    (history && history.length ? history.slice(-8).reverse().map(x =>
      `${x.time} · ${x.event} · ${x.pump} · ${Number(x.water_litres).toFixed(3)} L · soil ${x.soil_moisture_after}%`
    ).join('<br>') : 'No irrigation events recorded.');
}
async function v3IrrigationTick() {
  const index = Number($('v3irrNode').value || 0);
  const node = nodeStates[index];
  const moisture = node ? Number(node.soil) : Number($('v3moist').value);
  $('v3moist').value = moisture.toFixed(1);
  try {
    const d = await v3Post('/api/v3/irrigation', {
      soil_moisture: moisture, target: Number($('v3target').value),
      automatic: true, step_minutes: 5
    });
    if (node) {
      node.soil = d.updated_soil_moisture;
      updateNode(index);
    }
    $('v3moist').value = d.updated_soil_moisture;
    $('v3irrOut').innerHTML = `<b>${d.pump_on ? 'PUMP ON' : 'PUMP OFF'}</b><br>${d.message}<br>Water this step: ${d.water_this_step_litres} L<br><small>${d.note}</small>`;
    v3RenderIrrHistory(d.history, d.total_water_litres);
  } catch (e) { $('v3irrOut').textContent = e.message; }
}
function v3StartIrrigation() {
  if (v3IrrTimer) return;
  $('v3IrrStart').textContent = 'Monitoring active';
  v3IrrigationTick();
  v3IrrTimer = setInterval(v3IrrigationTick, 3000);
}
async function v3StopIrrigation() {
  if (v3IrrTimer) clearInterval(v3IrrTimer);
  v3IrrTimer = null;
  $('v3IrrStart').textContent = 'Start auto monitor';
  try {
    const index = Number($('v3irrNode').value || 0);
    const moisture = nodeStates[index] ? Number(nodeStates[index].soil) : Number($('v3moist').value);
    const d = await v3Post('/api/v3/irrigation', {
      soil_moisture: moisture, target: Number($('v3target').value),
      automatic: false, step_minutes: 5
    });
    $('v3irrOut').textContent = 'Automatic irrigation stopped. Pump OFF.';
    v3RenderIrrHistory(d.history, d.total_water_litres);
  } catch (e) { $('v3irrOut').textContent = 'Monitoring stopped. ' + e.message; }
}
async function v3DownloadAnalytics() {
  try {
    const nodes = nodeStates.map((n,i)=>({node:`Node ${i+1}`,temperature:n.st.T,humidity:n.st.H,soil_moisture:n.soil,energy_kwh:n.energy}));
    const r = await fetch('/api/v3/analytics/report',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({nodes})});
    if (!r.ok) { const d=await r.json(); throw new Error(d.error||'Report failed'); }
    const blob = await r.blob(), url = URL.createObjectURL(blob), a = document.createElement('a');
    a.href=url; a.download='greenhouse_node_snapshot.csv'; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
  } catch(e) { $('v3analyticsOut').textContent=e.message; }
}
