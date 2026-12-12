// Minimal DOM contract test of the actual scripts embedded in the fixture.
// No browser layout or accessibility-tree claims are made by this test.
const fs = require('fs'), assert = require('assert'), vm = require('vm');
const html = fs.readFileSync(process.argv[2], 'utf8');
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const payload = html.match(/<script type="application\/json">([\s\S]*?)<\/script>/)[1];
const run = (search, saved, initialY, blocked=false) => {
  const writes=[], scrolls=[], events={}, attrs={};
  function el(dataset={},top=0) {
    return {dataset, attrs:{}, style:{}, value:0, hidden:false, textContent:'',
      getClientRects(){return this.hidden?[]:[{}]},
      getBoundingClientRect(){return {top:typeof top==='function'?top():top}},
      setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]??null},
      removeAttribute(k){delete this.attrs[k]}, addEventListener(k,f){this[k]=f}};
  }
  const R={lang:"ru",classList:{add(){},remove(){}}};
  const en=el({setLang:"en"}),ru=el({setLang:"ru"}),label=el();
  label.attrs={"data-i18n-label-en":"Next rally","data-i18n-label-ru":"Следующий розыгрыш"};
  const trans=el();trans.attrs={"data-i18n-en":"Won","data-i18n-ru":"Выиграно"};
  const heading=el({},()=>R.lang==="ru"?400:1200);heading.id="h";
  const near=el({},()=>R.lang==="ru"?10:40);near.id="near";
  const input=el(),out=el(),dot=el(),line=el(),prev=el(),next=el();
  const svg=el();svg.parentElement=el();svg.querySelector=s=>s===".cursor"?dot:line;
  const fig={querySelector:s=>s.startsWith("script")?{textContent:payload}:s===".flow-svg"?svg:s===".readout"?out:input,querySelectorAll:()=>[prev,next]};
  const doc={documentElement:R,
    querySelectorAll:s=>({"h1,h2,h3,h4,section[id],article[id],figure[id]":initialY<80?[heading]:[near,heading],
      "[data-pair]":[],"[data-lang]":[],"[data-i18n-en]":[trans],
      "[data-i18n-label-en]":[label],"[data-set-lang]":[en,ru],"figure[data-flow]":[fig]}[s]||[]),
    getElementById:id=>id==="near"?near:heading,
    addEventListener:(k,f)=>(events[k]??=[]).push(f),
    dispatchEvent:e=>(events[e.type]||[]).forEach(f=>f())};
  const location={search,hash:"",href:"https://example.test/report"+search};
  const ctx={document:doc,URLSearchParams,URL,location,localStorage:{
      getItem:()=>{if(blocked)throw Error();return saved},setItem:(k,v)=>{if(blocked)throw Error();writes.push(v)}},
    history:{replaceState:(...a)=>attrs.url=a[2].href},window:{scrollY:initialY,scrollBy:v=>scrolls.push(v.top)},Event:class{constructor(type){this.type=type}}};
  scripts.forEach(s=>vm.runInNewContext(s,ctx));doc.dispatchEvent({type:"DOMContentLoaded"});
  return {R,en,ru,label,trans,input,out,writes,scrolls,attrs};
};
let q=run("?lang=ru","en",0);
assert.equal(q.R.lang,"ru");assert.match(q.out.textContent,/Розыгрыш 2/);
q.ru.click();assert.deepEqual(q.writes,["ru"]);assert.match(q.attrs.url,/lang=ru/);
q.input.value=0;q.input.input();assert.match(q.out.textContent,/Розыгрыш 1/);
q.en.click();assert.match(q.out.textContent,/Rally 1/);assert.equal(q.input.value,0);
assert.deepEqual(q.scrolls,[]);assert.equal(q.en.attrs["aria-pressed"],"true");
assert.equal(q.label.attrs["aria-label"],"Next rally");
q=run("?lang=xx","en",400);assert.equal(q.R.lang,"en");q.ru.click();
assert.deepEqual(q.scrolls,[-30]);assert.equal(q.trans.textContent,"Выиграно");
q=run("","en",0,true);assert.equal(q.R.lang,"ru");q.en.click();assert.equal(q.R.lang,"en");
console.log("Bilingual DOM contract: preference, URL, top/mid reading position, translated live scrubber, storage failure pass.");
