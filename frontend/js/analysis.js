(function(){
 const $=id=>document.getElementById(id);
 const sample={
  x:[500,1100,1800,2500,3200,3900,4600,5300,6000,6800,7600,8400,9200,10000],
  y:[48,62,76,93,115,143,176,220,267,330,405,498,610,740],
  linear:[65,92,119,146,173,200,227,254,281,308,335,362,389,416],
  poly:[48,61,77,96,119,147,181,222,270,326,392,468,555,655]
 };
 const sorted=(a)=>a.slice().sort((x,y)=>x-y);
 function drawFit(){if(!window.SECSTATCharts)return;const d=sample;SECSTATCharts.scatterFit('fitChart',{x:d.x,y:d.y},{x:d.x,y:d.linear},{x:d.x,y:d.poly});}
 function drawDiagnostics(){if(!window.SECSTATCharts)return;const fitted=[40,65,88,110,135,160,185,210,235,260,285,310,340,370,400];const residual=[8,-12,18,-20,7,23,-8,12,-25,15,-5,20,-18,10,-9];SECSTATCharts.residuals('residualChart',fitted,residual);SECSTATCharts.qq('qqChart',[-2.1,-1.5,-1.1,-.8,-.5,-.2,.2,.5,.8,1.1,1.5,2.1],[-2.0,-1.4,-1.2,-.7,-.4,-.1,.1,.6,.7,1.2,1.4,2.0]);}
 function drawCompare(){if(window.SECSTATCharts)SECSTATCharts.compare('compareChart',['Linear','Polynomial'],[31.2,18.4]);}
 function saveDemoSnapshot(model){const linear=model==='linear';const fitted=linear?sample.linear:sample.poly;const snapshot={dataset:{name:'M7 demo sample',rows:sample.x.length},run:{type:linear?'Linear regression':'Polynomial regression',params:{}},metrics:{adjusted_r_squared:linear?0.74:0.87,rmse:linear?31.2:18.4,linear_cv_rmse:31.2,model_cv_rmse:linear?31.2:18.4},plot_data:sample.x.map((x,i)=>({series:'observed',x,y:sample.y[i]})).concat(sample.x.map((x,i)=>({series:'fitted',x,y:fitted[i]})))};try{localStorage.setItem('secstat.latestAnalysis',JSON.stringify(snapshot));}catch(_error){}}
 drawFit();drawDiagnostics();drawCompare();
 const fit=$('fitBtn');if(fit)fit.addEventListener('click',()=>{const chosen=document.querySelectorAll('.checks input:checked');$('fitError').style.display=chosen.length?'none':'block';$('fitSuccess').style.display=chosen.length?'block':'none';if(chosen.length){const model=$('model').value;$('adjr2').textContent=model==='linear'?'0.74':'0.87';$('cvrmse').textContent=model==='linear'?'31.2 ms':'18.4 ms';saveDemoSnapshot(model);}});
 const reportItems=document.querySelectorAll('.report-item');const preview=$('reportPreview');
 const reportData=[
  ['Response-time analysis','Dataset: sim_seed42 · 1,000 rows · Seed 42','Polynomial','0.87','18.4 ms','The polynomial model captures nonlinear response-time behavior and outperforms the linear baseline on the sample dataset.'],
  ['Model validation summary','Comparison: Linear vs Polynomial · 5-fold CV','Polynomial','0.87','18.4 ms','Polynomial validation RMSE is 18.4 ms versus 31.2 ms for the linear baseline. Adjusted R² improves from 0.74 to 0.87.'],
  ['Traffic scenario summary','Scenario: 5,000 packets/s · sim_seed42','Polynomial','0.87','18.4 ms','The selected model predicts a response time of 240.5 ms in the illustrative high-load band.']
 ];
 function selectReport(index){const r=reportData[index];reportItems.forEach((el,i)=>el.classList.toggle('selected',i===index));if(!preview)return;preview.querySelector('h2').textContent=r[0];preview.querySelector('p.muted').textContent=r[1];const stats=preview.querySelectorAll('.report-stats b');stats[0].textContent=r[2];stats[1].textContent=r[3];stats[2].textContent=r[4];preview.querySelectorAll('p')[1].textContent=r[5];}
 reportItems.forEach((el,i)=>el.addEventListener('click',()=>selectReport(i)));
 const exp=$('exportBtn');if(exp)exp.addEventListener('click',()=>window.print());
 const create=$('createBtn');if(create)create.addEventListener('click',()=>{const el=document.createElement('div');el.className='report-item';el.innerHTML='<b>New sample report</b><small>Created locally · Ready to preview</small>';el.addEventListener('click',()=>{reportItems.forEach(x=>x.classList.remove('selected'));el.classList.add('selected');});$('reportList').prepend(el);});
})();
