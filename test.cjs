// External browser checks only. The document never enables script execution.
const {chromium,webkit} = require('playwright-core');
const {pathToFileURL} = require('node:url');
const path = require('node:path');
const assert = require('node:assert/strict');

async function main(){
  const wk=process.argv[2]==='--webkit';
  const tape=wk || process.argv[2]==='--tape';
  const args=process.argv.slice(tape?3:2);
  const panelsOnly=tape && args[0]==='--panels';
  const browser=wk ? await webkit.launch({headless:true,executablePath:process.env.WK_BIN})
                   : await chromium.launch({headless:true,executablePath:process.env.BROWSER||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  try {
    const page=await browser.newPage({javaScriptEnabled:false,viewport:{width:1280,height:900}});
    page.setDefaultTimeout(10000);
    const url=pathToFileURL(path.join(__dirname,tape?'../VECTOR-WebKit.html':'../CSS-Scientific-Calculator.html')).href;
    await page.goto(url);
    assert.equal(await page.locator('script,iframe,object,link').count(),0);
    console.log(wk?'WebKit':'Chromium',browser.version(),tape?'radio log':'animations');
    assert.equal(await page.locator('.warning').isVisible(),false);
    const engine=await page.locator('.engine').elementHandle();
    const sample=()=>engine.evaluate((node,fields)=>{
      const s=getComputedStyle(node), out={};
      for(const key of fields.split(' ')) out[key]=s.getPropertyValue('--'+key).trim();
      const css=(el,k,p=null)=>getComputedStyle(el,p).getPropertyValue(k).trim();
      const patterns=['abcdef','bc','abdeg','abcdg','bcfg','acdfg','acdefg','abc','abcdefg','abcdfg'];
      out.digits=[...node.querySelectorAll('.cell')].map(cell=>{
        const lit=[...cell.children].slice(0,7).filter(s=>css(s,'opacity')==='1').map(s=>s.className.at(-1)).join('');
        return (lit?patterns.indexOf(lit):' ')+(css(cell.querySelector('.point'),'opacity')==='1'?'.':'');
      }).join('').trim();
      // WebKit serializes adjacent CSS strings separately; Blink merges them.
      const text=el=>css(el,'content','::after').split(/(?<=")\s+(?=")/).map(x=>JSON.parse(x)).join('');
      out.readout=text(node.querySelector('.spoken'));
      out.formula=css(node.querySelector('.formula'),'content','::before');
      if(node.querySelector('.charge')){
        out.percent=text(node.querySelector('.percent'));
        out.bars=[...node.querySelectorAll('.battery i')].filter(el=>css(el,'opacity')==='1').length;
        out.alert=css(node.querySelector('.power-alert'),'content','::after');
      }
      if(css(node.querySelector('.sign'),'opacity')==='1') out.digits='−'+out.digits;
      const exp=node.querySelector('.exponent');
      if(css(exp,'display')!=='none')out.digits+=text(exp);
      return out;
    },process.env.FIELDS||'bank cursor power key action issue npanel nstored nmode ndepth nhused0 nhused4 nans nshift');
    const positions=()=>page.locator('.key').evaluateAll(keys=>Object.fromEntries(keys.map(el=>{
      const r=el.getBoundingClientRect();return [el.dataset.key,[r.x+r.width/2,r.y+r.height/2]];
    })));
    let xy=await positions();
    const click=async key=>{
      const now=Date.now();
      if(!xy[key])throw Error('Unknown key: '+key);
      if(!xy[key][0])xy=await positions();
      await page.mouse.click(...xy[key]);
      if(process.env.PERF)console.log('click',key,Date.now()-now);
      if(process.env.TRACE)console.log(await sample());
    };
    if(process.env.TRACE)console.log(await sample());
    if(process.env.PERF && !wk){
      const cdp=await page.context().newCDPSession(page);
      await cdp.send('Performance.enable');
      const metrics=async()=>Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.filter(x=>['RecalcStyleCount','RecalcStyleDuration','TaskDuration','LayoutDuration','Timestamp'].includes(x.name)).map(x=>[x.name,x.value]));
      console.log('start',await metrics());
      const coords=await page.locator('.k-2').boundingBox();
      for(let n=0;n<6;n++) {
        await page.mouse.click(coords.x+20,coords.y+15);
        console.log((await metrics()).RecalcStyleDuration);
      }
      await page.waitForTimeout(600);
      console.log('idle',await metrics());
      assert.equal((await sample()).digits,'222222');
      await click('ac');
    }
    const press=async seq=>{for(const key of seq.split(' ')) await click(key);return sample()};
    if(args.length && !panelsOnly){
      const s=await press(args.join(' '));
      console.log(s);
      if(process.env.SHOT)await page.screenshot({path:path.resolve(process.env.SHOT),fullPage:true});
      return;
    }
    const tests=[
      ['2 plus 3 mul 4 equals','14'],['mul 2 equals','28'],['ans minus 8 equals','20'],
      ['ac 8 div 4 div 2 equals','1'],['ac 9 minus 4 minus 3 equals','2'],
      ['ac 1 1 plus mul 2 equals','22'],['ac 2 power 3 mul 4 equals','32'],
      ['ac 2 open 3 plus 4 equals','14'],['ac open 1 plus 2 close open 3 plus 4 close equals','21'],
      ['ac 2 plus 3 mul open 4 minus 2 close square equals','14'],
      ['ac sqrt open 1 2 plus 4 equals','4'],['ac 1 div open 2 plus 3 close equals','0.2'],
      ['ac 2 power open 2 plus 1 equals','8'],['ac 0 dot 1 plus dot 2 equals','0.3'],
      ['ac dot 0 0 1 0 dot','0.0010'],['del del del','0.0'],['del','0.'],['del','0'],
      ['ac 9 neg plus 1 equals','−8'],['ac minus 3 mul 2 equals','−6'],
      ['ac 1 2 3 4 5 6 7 8 9 0 1 2 equals','123456789012'],
      ['ac 1 div 3 equals','0.33333333333'],['mul 3 equals','1'],
      ['ac 2 sqrt','1.41421356237'],['square equals','2'],['ac 8 recip equals','0.125'],
      ['ac 2 0 0 plus 1 0 pct equals','220'],['ac 5 0 pct equals','0.5'],
      ['ac 5 shift power equals','120'],['ac 0 shift power equals','1'],
      ['ac 2 shift square equals','8'],['ac 8 neg shift sqrt equals','−2'],
      ['ac 2 power 1 0 equals','1024'],['ac 2 power neg 3 equals','0.125'],
      ['ac 1 0 power 2 0 equals','1ᴇ+20'],['recip equals','1ᴇ−20'],
      ['ac 3 0 sin','0.5'],['ac sin 3 0 equals','0.5'],['ac cos 6 0 close equals','0.5'],
      ['ac tan 4 5 equals','1'],['ac sin 9 0 close plus cos 0 equals','2'],
      ['ac shift sin 0 dot 5 equals','30'],['ac 1 shift cos equals','0'],['ac 1 shift tan equals','45'],
      ['ac log 1 0 0 equals','2'],['ac shift log 3 equals','1000'],
      ['ac shift pi ln equals','1'],['ac shift ln 1 equals','2.71828182846'],
      ['ac mode sin pi div 2 equals','1'],['ac pi equals','3.14159265359'],['ac cos pi equals','−1'],
      ['mode ac 1 0 mplus ac 3 mminus ac mr equals','7'],['ac 5 mul mr equals','35'],
      ['history h1 plus 1 equals','8'],['history clearHistory exit ac ans equals','8'],
      ['ac 2 plus 3 mul 4 del del del 9 equals','11'],['del del 7 equals','9'],
      ['ac 1 div 0 equals','0','zero'],['del 4 equals','0.25'],
      ['ac 9 neg sqrt','−9','root'],['neg sqrt equals','3'],['ac 0 log','0','logarithm'],
      ['ac 2 shift sin','2','inverse'],['ac tan 9 0 equals','90','angle'],
      ['ac 2 neg power 0 dot 5 equals','0.5','power'],['ac 7 0 shift power','70','factorial'],
      ['ac 1 0 power 1 0 0 equals','100','range'],['ac 3 plus equals','3','missing'],
      ['ac 2 plus 2 equals','4'],['ac 1 1 1 1 1 1 1 1 1 1 1 1 1','111111111111','digits'],
      ['ac open open open open open open','0','deep'],['1 equals','1'],
      ['ac dot 1 plus dot 2 minus dot 3 equals','0'],['ac 5 div 2 power 0 equals','5'],
      ['ac minus open 2 plus 3 close mul 2 equals','−10'],['ac neg sin 3 0 equals','−0.5'],
      ['ac 2 power neg open 1 plus 2 close equals','0.125'],
      ['ac 3 plus 4 mul 2 minus 1 0 div 5 equals','9'],
      ['ac 9 div open 2 minus 2 equals','2','zero'],['del 1 equals','9'],
      ['ac 1 0 power neg 2 0 plus 0 equals','1ᴇ−20'],['ac 6 9 shift power equals','1.71122452428ᴇ+98'],
      ['ac 2 power open 3 power 2 equals','512'],['ac 1 0 0 0 0 0 0 0 0 0 0 0 minus 1 equals','99999999999'],
      ['ac mc mr','0','noMem'],['ac 1 2 dot 3 4 del 9 equals','12.39'],
      ['ac 1 0 power 9 9 equals','1ᴇ+99'],['recip equals','1ᴇ−99'],
    ];
    const failures=[];
    const checkBattery=(s,used)=>{
      const left=64-used;
      assert.equal(s.cursor,String(used));
      assert.equal(s.percent,Math.round(100*left/64)+'%');
      assert.equal(s.bars,Math.ceil(left/16));
      assert.equal(s.power,left===0?'empty':left<=16?'low':'on');
      assert.equal(s.alert,left===0?'"电量耗尽"':left<=16?'"低电量"':'none');
    };
    const reset=async()=>{
      if(await page.locator('.shutdown').isVisible()){
        await page.locator('.shutdown').click();
        assert.equal(await page.locator('.readout').isVisible(),false);
        assert.equal(await page.locator('.panel').isVisible(),false);
        assert.equal(await page.locator('.key label:visible').count(),0);
      }
      await page.locator('.reset').click();
      const s=await sample();
      checkBattery(s,0);
      assert.deepEqual([s.digits,s.nmode,s.nshift,s.nstored,s.nans,s.nhused0,s.npanel],['0','deg','0','0','0','0','pad']);
      assert.equal(await page.locator('.readout').isVisible(),true);
      assert.equal(await page.locator('.slot :checked').count(),0);
    };
    if(tape && !panelsOnly)await reset();
    // Reset only between independent groups. Keep DEL, Ans, mode, memory
    // and history chains intact. All upstream inputs and expectations stay.
    const breaks=new Set([8,14,26,36,44,55,64,72,78,82]);
    const start=panelsOnly?82:0;  // Last batch populates all five history slots.
    for(const [index,[seq,expect,issue='ok']] of tests.entries()){
      if(index<start)continue;
      if(tape && breaks.has(index))await reset();
      const s=await press(seq);
      if(s.digits!==expect || s.issue!==issue || s.readout!==s.digits){
        console.error('FAIL',seq,expect,issue,s);failures.push(seq);
      }
    }
    console.log('Completed',tests.length-start,'cases;',failures.length,'failed');
    assert.equal((await press('help')).npanel,'help');
    assert.equal((await press('exit')).npanel,'pad');
    const history=await press('history');
    assert.equal(history.nhused4,'1');assert.equal(history.npanel,'history');
    assert.equal((await press('clearHistory')).nhused0,'0');
    await press('exit');
    if(tape){
      await reset();
      const saved=await press('mode 7 equals mplus ac history');
      checkBattery(saved,6);
      assert.deepEqual([saved.nmode,saved.nstored,saved.nhused0,saved.npanel],['rad','1','1','history']);
      await reset();
      const seq=('1 '+'plus 1 '.repeat(31)+'equals').split(' ');
      let previous=0;
      for(const used of [1,16,32,47,48,63,64]){
        const s=await press(seq.slice(previous,used).join(' '));
        checkBattery(s,used);
        previous=used;
      }
      const full=await sample();
      assert.equal(full.digits,'32');assert.match(full.formula,/=/);
      assert.equal(await page.locator('.readout').isVisible(),true);
      assert.equal(await page.locator('.shutdown').isVisible(),false);
      assert.deepEqual(await press('9 ac'),full);
      await reset();
      assert.equal((await press('1 2 plus 3 equals')).digits,'15');
      console.log('Battery levels, discharge, locked keys and power cycling passed.');
    }
    await press('ac 2 plus 2 equals');
    for(const [width,height] of [[1280,720],[1024,768],[1200,640],[390,844],[360,740],[320,568]]){
      await page.setViewportSize({width,height});
      xy=await positions();
      assert.equal((await sample()).digits,'4','resize must preserve the result');
      const sizes=await page.evaluate(()=>{
        const r=document.querySelector('.case').getBoundingClientRect();
        const keys=[...document.querySelectorAll('.grid .key,.bar .key,.power')];
        const misses=keys.filter(key=>{const b=key.getBoundingClientRect();return document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)?.closest('.key,.power')!==key;});
        return {width:document.documentElement.scrollWidth,top:r.top,bottom:r.bottom,misses:misses.map(k=>k.dataset.key)};
      });
      console.log(width,height,sizes);
      assert.equal(sizes.width,width);
      assert.deepEqual(sizes.misses,[]);
      assert.ok(sizes.bottom<=height);
      assert.equal((await press('ac 2 plus 2 equals')).digits,'4');
    }
    const touch=await browser.newPage({javaScriptEnabled:false,hasTouch:true,isMobile:true,viewport:{width:390,height:844}});
    await touch.goto(url);
    for(const key of ['1','1','plus','5','equals'])await touch.locator('.k-'+key).tap();
    const text=await touch.locator('.spoken').evaluate(el=>getComputedStyle(el,'::after').content);
    assert.equal(text.split(/(?<=")\s+(?=")/).map(x=>JSON.parse(x)).join(''),'16');
    if(tape){
      await touch.locator('.power').tap();
      assert.equal(await touch.locator('.readout').isVisible(),false);
      await touch.locator('.power').tap();
      assert.equal(await touch.locator('.readout').isVisible(),true);
      assert.equal(await touch.locator('.percent').evaluate(el=>getComputedStyle(el,'::after').content),'"100%"');
    }
    console.log('Touch, resizing and panel checks passed.');
    assert.deepEqual(failures,[]);
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
