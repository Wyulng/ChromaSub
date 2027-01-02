/* Run the shared layout arithmetic with mocked drawing calls. */
const fs = require("node:fs");
const assert = require("node:assert/strict");
const source = fs.readFileSync(__dirname + "/../tjs/chromasub_runtime.tjs","utf8");
// TJS substring takes a length. JS substr matches that contract.
const paint = source.slice(source.indexOf("function csGlyphEntryText("),source.indexOf("function csSubtitleGlyph("))
    .replaceAll(".count",".length").replaceAll(".add(",".push(").replaceAll("!== void","!== undefined").replace(/\bvoid\b/g,"undefined").replaceAll(".substring(", ".substr(")
    .replaceAll("%[i: i, x: global.csGlyphEntryX(entry, i)]","({i: i, x: global.csGlyphEntryX(entry, i)})")
    .replaceAll("%[x: x, text: s]","({x: x, text: s})")
    .replaceAll("%[text: subParts[s], y: y, size: subSize, stroke: 2, lang: 0, language: sub]","({text: subParts[s], y: y, size: subSize, stroke: 2, lang: 0, language: sub})")
    .replaceAll("%[text: mainParts[m], y: y, size: mainSize, stroke: edge, lang: 1, language: global.kag.languageType]","({text: mainParts[m], y: y, size: mainSize, stroke: edge, lang: 1, language: global.kag.languageType})")
    .replaceAll("%[primary: primary, secondary: secondary, mainSize: mainSize, subSize: subSize, color: global.csSubtitleColor(), lines: lines]","({primary: primary, secondary: secondary, mainSize: mainSize, subSize: subSize, color: global.csSubtitleColor(), lines: lines})");
const modes = source.slice(source.indexOf("function csSecondary("),source.indexOf("function csSubtitleColor("));
const lines = [];
const mock = {
    kag:{languageType:1},
    ChromaSub:{cfg:{outlineStrength:1.6,fontSize:0,mainLangFontScale:1.12,subLangFontScale:1.18}},
    csClamp:(x,a,b)=>Math.min(b,Math.max(a,x)),
    csSubtitleColor:()=>0x883936,
    csSubtitleLine:(_,text,y,size,stroke,color,lang)=>lines.push({text,y,size,stroke,color,lang})
};
Object.assign(mock,Function("global",modes+";return {csSecondary,csLanguageMode,csStyledMode,csFontFace}")(mock));
Object.assign(mock, Function("global","int", paint+";return {csNativeFontLanguage,csGlyphEntryText,csGlyphEntryX,csRowText,csStoreGlyph,csSubtitleWrap,csSubtitleLayout};")(mock,Math.trunc));
const layout = Function("global","int",paint+";return csSubtitlePaint;")(mock,Math.trunc);
// Exercise the actual fill pass with prefixes of different widths.
const inkCode=source.slice(source.indexOf("function csScalarLength("),source.indexOf("function csSubtitleLine("))
    .replace("global.Layer.drawText incontextof layer","global.Layer.drawText")
    .replaceAll(".substring(", ".substr(")
    .replace(/#\(([\w.]+)\.charAt\(([^)]+)\)\)/g,"$1.charCodeAt($2)");
const fills=[];
const inkMock={...mock,Layer:{drawText:(x,y,t,c)=>{if(c===0xFFFFFF) fills.push([x,y]);}},csLog(){}};
const inkApi=Function("global","int",inkCode+";return {csScalarLength,csNeedsYaHei,csSetRunFont,csInkRun,csSubtitleInk};")(inkMock,Math.trunc);
Object.assign(inkMock,inkApi);
Object.assign(mock,inkApi);
const ink=inkApi.csSubtitleInk;
const {execFileSync}=require("node:child_process");
const [bits,extra]=JSON.parse(execFileSync(process.platform==="win32"?"python":"python3",["-c",
    "from pathlib import Path; from src.plugin.embed_tjs import smiley_coverage; import json; print(json.dumps(smiley_coverage(Path('fonts/SmileySans-Oblique.ttf'))))"
],{cwd:__dirname+"/..",encoding:"utf8"}));
mock.ChromaSub.smileyBits=bits;
mock.ChromaSub.smileyExtra=extra;
for(const text of ["「","「今天","「今天Live的气氛真好！」"]) {
    ink({font:{getTextWidth:t=>t.length*40}},400,168,text,47,3,0,1);
    assert.deepEqual(fills.at(-1),[400,168]);
}
assert.equal(mock.csFontFace(1),"微软雅黑");
mock.__csSmiley=true;
inkMock.__csSmiley=true;
const nameFont={face:"original",bold:false,height:31,getTextWidth:t=>t.length*30};
const nameDraws=[];
inkMock.Layer.drawText=(x,y,t,c)=>nameDraws.push([x,y,t,c,nameFont.face,nameFont.bold]);
ink({font:nameFont},12,5,"【山下】",37,3,0x883936,1);
assert.deepEqual(nameDraws.at(-1),[12,5,"【山下】",0xffffff,",得意黑",true]);
assert.equal(nameDraws.filter(d=>d[3]===0x883936).length,8);
assert.deepEqual([nameFont.face,nameFont.bold,nameFont.height],["original",false,31]);
// The leading comma is needed for the process-private face in this engine.
assert.equal(mock.csFontFace(1),",得意黑");
assert.equal(mock.csFontFace(0),"Yu Gothic");
assert.equal(mock.csFontFace(2),"Microsoft JhengHei");
console.log("fixed horizontal origins and per-language font selection passed");
// Real font cmap, including the missing U+5D8C from the game.
assert.equal(inkApi.csNeedsYaHei("嶌",0,1),true);
assert.equal(inkApi.csNeedsYaHei("越",0,1),false);
assert.equal(inkApi.csScalarLength(extra,0),2);
assert.equal(inkApi.csNeedsYaHei(extra,0,2),false);
const runFont={face:"original",bold:false,italic:false,height:24,
    getTextWidth(t){return Array.from(t).length*(this.face==="微软雅黑"?43:40);}};
const runLayer={font:runFont};
const runs=[];
inkMock.Layer.drawText=(x,y,t,c)=>{
    if (c===0xffffff) runs.push([x,y,t,runFont.face,runFont.height,runFont.italic,runFont.bold]);
};
for (const prefix of ["嶌","嶌越","嶌越今天","嶌越今天Live"]) {
    runs.length=0;
    ink(runLayer,400,168,prefix,47,3,0x883936,1);
    assert.deepEqual(runs[0],[400,168,"嶌","微软雅黑",43,true,true]);
    if(prefix.length>1) assert.deepEqual(runs[1],[445,168,prefix.slice(1),",得意黑",47,false,true]);
    assert.equal(runs.map(r=>r[2]).join(""),prefix);
}
for(const [x,y,size] of [[12,5,37],[400,88,33]]) {
    runs.length=0;
    ink(runLayer,x,y,"【嶌嶌越】",size,3,0x883936,1);
    assert.deepEqual(runs.map(r=>r[2]),["【","嶌嶌","越】"]);
    assert.equal(runs[1][3],"微软雅黑");
    assert.equal(runs[2][3],",得意黑");
}
for (const lang of [0,2]) {
    runs.length=0;
    ink(runLayer,400,88,"嶌越",31,2,0x883936,lang);
    assert.equal(runs.length,1);
    assert.equal(runs[0][3],mock.csFontFace(lang));
}
runs.length=0;
const mixed="嶌越".repeat(23);
const mixedRows=mock.csSubtitleWrap(mixed,27,runLayer,47,1);
assert.equal(mixedRows.join(""),mixed);
assert.ok(mixedRows[0].length===27);
for(const row of mixedRows) assert.ok(ink(runLayer,0,0,row,47,0,0,1,true)<=1200);
const current='「最近我养成了习惯，会把有新发现或者觉得感动的瞬间记下来」';
const wrapSC=t=>mock.csSubtitleWrap(t,27,runLayer,47,1);
assert.deepEqual(wrapSC(current),[current]);
const full='简'.repeat(23)+'，'+'简'.repeat(6);
for(let n=1;n<=12;n++) assert.deepEqual(wrapSC(full+'字'.repeat(n)),[full,'字'.repeat(n)]);
assert.deepEqual(wrapSC('简'.repeat(30)+'。字'),['简'.repeat(29),'简。字']);
assert.deepEqual(wrapSC('简'.repeat(30)+extra.slice(0,2)),['简'.repeat(30),extra.slice(0,2)]);
// Replay every prefix at primary and secondary sizes with proportional glyphs.
for (const [lang,glyph] of [[0,'あ'],[2,'繁']]) for (const size of [31,44]) {
    const font={getTextWidth(t){
        assert.equal(this.face,mock.csFontFace(lang));
        assert.equal(this.height,size);
        return Array.from(t).reduce((w,c)=>w+(c==='i'?10:size),0);
    }};
    const prefix=glyph.repeat(Math.floor(1200/size)-3)+'、'+'i'.repeat(Math.floor((1200%size+2*size)/10));
    const sentence=prefix+glyph.repeat(10);
    for(let n=1;n<=sentence.length;n++){
        const t=sentence.slice(0,n);
        const rows=mock.csSubtitleWrap(t,Math.floor(1120/size),{font},size,lang);
        assert.equal(rows.join(''),t);
        assert.equal(rows[0],t.slice(0,prefix.length));
    }
}
assert.equal(runs.length,0);
assert.deepEqual([runFont.face,runFont.height,runFont.italic,runFont.bold],["original",24,false,false]);
console.log("Smiley Sans cmap, mixed fallback, stable prefixes and measured wrapping passed");
let total=0;
function check(main,sub,primary,secondary) {
    const rows=[];
    const dual=sub!==undefined && sub!==main;
    const width=dual?42:28, step=dual?26:39;
    for (const str of dual?[primary,secondary]:[primary]) {
        for(let i=0;i<str.length;i+=width)
            rows.push({offset:i?step:0,chars:Array.from(str.slice(i,i+width))});
    }
    lines.length=0;
    mock.kag={languageType:main,subLanguageType:sub};
    assert.ok(mock.csStyledMode());
    assert.equal(mock.csSecondary(),dual?sub:-1);
    layout({__csRows:rows,font:{height:step},fillRect(){}});
    assert.equal(lines.map(l=>l.text).join(""),(dual?secondary:"")+primary);
    assert.equal(lines.filter(l=>l.lang===main).map(l=>l.text).join(""),primary);
    if(dual) {
        assert.equal(lines[0].lang,sub);
        assert.ok(lines[0].size<lines.at(-1).size);
    }
    assert.equal(lines.find(l=>l.lang===main).y,dual?168:88);
    if(dual) assert.equal(lines[0].y,88);
    let bottom=80;
    for (const l of lines) {
        assert.ok(l.text.length*l.size<=(l.lang===1?1310:1120));
        assert.ok(l.y-l.stroke>=bottom && l.stroke>0);
        bottom=l.y+l.size+l.stroke;
    }
    assert.ok(bottom<=282,JSON.stringify({bottom,main,sub}));
    total++;
}
const glyphs=["あ","简","繁"];
for (const main of [0,1,2]) for (const sub of [undefined,0,1,2]) {
    for (let n of [5,29,30,31,43,46,56,70,81]) for(let m of [6,39,45,52,83])
        check(main,sub,"「"+glyphs[main].repeat(n)+"」","「"+(glyphs[sub]||"").repeat(m)+"」");
    check(main,sub,"「"+"文".repeat(29)+"，还有下一句。」","「"+"あ".repeat(42)+"、続きです。」");
    for (const line of lines) assert.ok(!"。，、」".includes(line.text[0]));
}
console.log(total+" layouts passed across 12 language settings");
check(1,0,"简体","かな");
assert.deepEqual(lines.map(l=>l.size),[31,47]);
check(0,1,"かな","简体");
assert.deepEqual(lines.map(l=>l.size),[33,44]);

// Once overflow occurs, appending glyphs must not pull a phrase back up.
for (const [limit,first,tail] of [[27,"简".repeat(22)+"。","对不起……」"],[36,"あ".repeat(34)+"。","すみません……」"]]) {
    const sentence=first+tail;
    for(let n=limit+1;n<=sentence.length;n++) {
        const parts=mock.csSubtitleWrap(sentence.slice(0,n),limit);
        assert.equal(parts[0],first);
        assert.equal(parts.join(""),sentence.slice(0,n));
    }
}
console.log("stable phrase boundaries during streaming");
// Naive estimates give two rows per language, but the punctuation break
// creates a third primary row at full size. The bottom must still fit.
check(1,0,"简".repeat(22)+"。"+"简".repeat(31),"あ".repeat(70));
assert.ok(lines.at(-1).size<47);

// Exercise the TJS duration wrapper with a stand-in for the message layer.
const stream = source.slice(source.indexOf("function csBindStream("),source.indexOf("function csHookMessageLayer("))
    .replace("(this.__csOrigClear incontextof this)(...)", "this.__csOrigClear(...arguments)")
    .replaceAll(" incontextof ml", "").replace("(this.__csFadeTime incontextof this)(...)", "this.__csFadeTime(...arguments)")
    .replace(/\bvoid\b/g,"undefined");
const hooks = Function("global", stream+";return {bind:csBindStream,unbind:csUnbindStream};")(mock);
const original = function(t){ assert.equal(this,ml);return t+40; };
const ml = {calcChFadeTime:original,textLayer:{width:1920,__chromasubDrawWrapped:true}};
mock.ChromaSub.enabled=true;
mock.kag={languageType:1};
hooks.bind(ml);
const wrapped = ml.calcChFadeTime;
hooks.bind(ml);
assert.equal(ml.calcChFadeTime,wrapped);
assert.equal(ml.calcChFadeTime(10),0);
mock.ChromaSub.enabled=false;
assert.equal(ml.calcChFadeTime(10),50);
mock.ChromaSub.enabled=true;
mock.kag={languageType:99};
assert.equal(ml.calcChFadeTime(10),50);
mock.kag={languageType:1};
ml.textLayer.__chromasubDrawWrapped=false;
assert.equal(ml.calcChFadeTime(10),50);
hooks.unbind(ml);
assert.equal(ml.calcChFadeTime,original);
console.log("Streaming duration and restoration checks passed");

// Replay interleaved game coordinates on the same text layer across mode changes.
const glyphCode=source.slice(source.indexOf("function csGlyphEntryText("),source.indexOf("function csWrapDrawText("))
    .replace("rows.add(%[offset:0,chars:[]])","rows.push({offset:0,chars:[]})")
    .replaceAll("%[i: i, x: global.csGlyphEntryX(entry, i)]","({i: i, x: global.csGlyphEntryX(entry, i)})")
    .replaceAll("%[x: x, text: s]","({x: x, text: s})")
    .replaceAll("%[text: subParts[s], y: y, size: subSize, stroke: 2, lang: 0, language: sub]","({text: subParts[s], y: y, size: subSize, stroke: 2, lang: 0, language: sub})")
    .replaceAll("%[text: mainParts[m], y: y, size: mainSize, stroke: edge, lang: 1, language: global.kag.languageType]","({text: mainParts[m], y: y, size: mainSize, stroke: edge, lang: 1, language: global.kag.languageType})")
    .replaceAll("%[primary: primary, secondary: secondary, mainSize: mainSize, subSize: subSize, color: global.csSubtitleColor(), lines: lines]","({primary: primary, secondary: secondary, mainSize: mainSize, subSize: subSize, color: global.csSubtitleColor(), lines: lines})")
    .replaceAll(".count",".length").replaceAll(".add(",".push(").replace(/\bvoid\b/g,"undefined");
const glyphApi=Function("global","int",glyphCode+";return {tick:csHoldSubtitles,emit:csSubtitleGlyph,restore:csRestoreSubtitleLayer,bandEmpty:csSubtitleBandEmpty,remember:csRememberHold};")(mock,Math.trunc);
Object.assign(mock,{csRememberHold:glyphApi.remember,csSubtitleBandEmpty:glyphApi.bandEmpty,csRestoreSubtitleLayer:glyphApi.restore});
const emit=glyphApi.emit;
Object.assign(mock,{System:{getTickCount:Date.now},csLog:()=>{},csColorLum:c=>c,
    csU32:c=>c<0?c+4294967296:c,
    csSubtitlePaint:l=>{lines.length=0;layout(l);},
    csSubtitleStreamPaint:l=>{lines.length=0;layout(l);}});
const body={font:{height:39},fillRect(){}};
mock.ChromaSub.serial=1;
for(const main of [0,1,2]) for(const sub of [undefined,0,1,2]) {
    mock.ChromaSub.serial++;
    mock.kag={languageType:main,subLanguageType:sub};
    const dual=main!==sub && sub!==undefined;
    const step=dual?26:39;
    const text=glyphs[main].repeat(12);
    for(let i=0;i<text.length;i++) {
        emit(body,470+i*step,137,"?",0);
        emit(body,468+i*step,135,text[i],255);
        assert.equal(lines.find(l=>l.lang===main).y,dual?168:88);
        if(dual) emit(body,468+i*step,170.6,glyphs[sub],255);
        assert.equal(lines.map(l=>l.text).join(""),(dual?glyphs[sub].repeat(i+1):"")+text.slice(0,i+1));
    }
}
console.log("12 incremental language modes passed");

// Two flush-left rows per language. Check every prefix, including
// the time before a secondary glyph has arrived and after a menu swap.
const nativeSets=[
    ["源ノ角ゴシックB","思源黑体B","思源黑體B"],
    ["ＭＳ Ｐゴシック","微软雅黑","微軟正黑體"],
    ["Yu Gothic Medium","Microsoft YaHei UI Bold","Microsoft JhengHei UI"],
    ["メイリオ","@宋体","新細明體"],
    ["Noto Sans CJK JP","Noto Serif SC","Noto Sans CJK TC Black"],
    ["SourceHanSerifJP-Bold","Source Han Sans CN","Source Han Sans TW"],
    ["游明朝","仿宋_GB2312","標楷體"],
    ["MS Mincho","SimHei","PMingLiU"],
    ["IPAexゴシック",",得意黑","PingFang HK"],
    ["ヒラギノ角ゴ ProN W6","等线","MingLiU_HKSCS"]
];
for(const set of nativeSets) set.forEach((face,lang)=>assert.equal(mock.csNativeFontLanguage(face),lang,face));
for(const face of [undefined,null,"","Arial","Noto Sans CJK","Noto Sans CJK KR","Source Han Sans","Other,SimHei","Test宋体","|"])
    assert.equal(mock.csNativeFontLanguage(face),-1,face);
assert.equal(mock.csNativeFontLanguage(" ,@ｍｓ　明朝,SimHei"),0);
const dualBody={font:{},fillRect(){}};
for(const nativeFaces of nativeSets)
for(const main of [0,1,2]) for(const sub of [0,1,2]) {
    if(main===sub) continue;
    mock.kag={languageType:main,subLanguageType:sub};
    const expected=["","",""];
    for(const r of [0,1,2,3]){
        const lang=r<2?main:sub;
        dualBody.font.face=nativeFaces[lang];
        const text=r===1 && main===1?"意时间吧。":glyphs[lang].repeat(r%2?5:42);
        for(let i=0;i<text.length;i++){
            emit(dualBody,468+i*26,135+r*35.6,text[i],255);
            expected[lang]+=text[i];
            for(const which of [main,sub])
                assert.equal(lines.filter(l=>l.lang===which).map(l=>l.text).join(""),expected[which]);
        }
    }
}
console.log("flush-left bilingual continuation rows stay in their original language");

// A menu redraw can change languages without advancing the dialogue serial.
mock.ChromaSub.enabled=true;
for(const main of [0,1,2]) {
    mock.ChromaSub.serial++;
    const layer={width:1920,font:{height:39},fillRect(){},getMainPixel(){return 0;}};
    for(const sub of [undefined,main,undefined,(main+1)%3,(main+2)%3,main]) {
        mock.kag={languageType:main,subLanguageType:sub};
        lines.length=0;
        glyphApi.restore(layer);
        assert.equal(lines.length,0,"restored previous language");
        emit(layer,468,135,glyphs[main],255);
        assert.equal(lines.map(l=>l.text).join(""),glyphs[main]);
        emit(layer,507,135,glyphs[main],255);
        glyphApi.remember(layer);
    }
}
console.log("Same-dialogue language switches passed");

// Proportional Latin must keep every letter. The old pitch grid collapsed Live to Le/Lv.
function emitRun(layer, text, y, advances, origin=468) {
    let x = origin;
    for (let i=0;i<text.length;i++) {
        emit(layer, x, y, text[i], 255);
        x += advances ? advances[text[i]] ?? 26 : 26;
    }
}
const liveCn = "这次Live的气氛，可不像以前那种街头Live。";
const liveJp = "俺たちがライブを行うのは、以前のストリートライブの雰囲気とは違う。";
const latinAdvance = {L:13,i:7,v:14,e:15};
mock.ChromaSub.serial++;
mock.kag={languageType:1,subLanguageType:0};
const liveLayer={font:{height:26},fillRect(){}};
emitRun(liveLayer, liveCn, 135, latinAdvance);
emitRun(liveLayer, liveJp, 170.6, null);
const livePaint = lines.map(l=>l.text).join("");
assert.equal(livePaint, liveJp+liveCn);
assert.equal(livePaint.includes("Live"), true);
assert.equal(/这次Le的|街头Lv。|街头ie。/.test(livePaint), false);
mock.ChromaSub.serial++;
mock.kag={languageType:1};
const liveSingle={font:{height:39},fillRect(){}};
emitRun(liveSingle, liveCn, 135, {L:20,i:10,v:20,e:22}, 468);
assert.equal(lines.map(l=>l.text).join(""), liveCn);
console.log("proportional Live glyphs preserved");

// The game clears the text-layer bitmap after the line finishes. Restore the
// held subtitle when that band reads back empty, including after a duplicate redraw.
mock.ChromaSub.serial++;
mock.ChromaSub.enabled=true;
mock.kag={languageType:1,subLanguageType:0};
const holdLayer={
    width:1920,
    font:{height:26},
    __chromasubDrawTag:"fore.text",
    pixels:{},
    fillRect(){ this.pixels={}; },
    getMainPixel(x,y){ return this.pixels[x+","+y]||0; }
};
mock.csSubtitlePaint=l=>{
    lines.length=0;
    layout(l);
    l.pixels["520,140"]=0xFFFFFF;
};
emitRun(holdLayer, liveCn, 135, latinAdvance);
emitRun(holdLayer, liveJp, 170.6, null);
assert.equal(lines.map(l=>l.text).join(""), liveJp+liveCn);
var paintsBeforeDup = lines.length;
emit(holdLayer, 468, 135, liveCn[0], 255);
assert.equal(lines.length, paintsBeforeDup);
assert.equal(lines.map(l=>l.text).join(""), liveJp+liveCn);
holdLayer.pixels={};
lines.length=0;
assert.equal(glyphApi.bandEmpty(holdLayer), true);
glyphApi.restore(holdLayer);
assert.equal(lines.map(l=>l.text).join(""), liveJp+liveCn);
assert.equal(holdLayer.pixels["520,140"], 0xFFFFFF);
glyphApi.restore(holdLayer);
assert.equal(lines.map(l=>l.text).join(""), liveJp+liveCn);
mock.ChromaSub.serial++;
holdLayer.pixels={};
lines.length=0;
glyphApi.restore(holdLayer);
assert.equal(lines.length, 0);
console.log("cleared subtitle band restored until the next line");

// After the line finishes, a duplicate redraw of a cleared band must restore
// immediately. Waiting for the idle timer is what made the finished subtitle blink.
mock.ChromaSub.serial++;
mock.ChromaSub.enabled = true;
mock.kag = {languageType: 1, subLanguageType: 0};
const endLayer = {
    width: 1920,
    font: {height: 26},
    __chromasubDrawTag: "fore.text",
    pixels: {},
    fillRect() { this.pixels = {}; },
    getMainPixel(x, y) { return this.pixels[x + "," + y] || 0; }
};
mock.csSubtitlePaint = l => {
    lines.length = 0;
    layout(l);
    l.pixels["520,140"] = 0xFFFFFF;
};
emitRun(endLayer, liveCn, 135, latinAdvance);
emitRun(endLayer, liveJp, 170.6, null);
endLayer.pixels = {};
lines.length = 0;
emit(endLayer, 468, 135, liveCn[0], 255);
assert.equal(lines.map(l => l.text).join(""), liveJp + liveCn);
assert.equal(endLayer.pixels["520,140"], 0xFFFFFF);
console.log("cleared end-of-line redraw restored immediately");

// An asynchronous bitmap clear can occur between processCh and presentation,
// with no duplicate glyph callback. The next frame must already contain ink.
mock.csEachMessage0=cb=>cb({textLayer:endLayer},"fore");
mock.System.getTickCount=()=>1016;
mock.ChromaSub.holdGlyphTick=1000;
endLayer.pixels={};
lines.length=0;
glyphApi.tick();
assert.equal(lines.map(l=>l.text).join(""),liveJp+liveCn,"blank first frame after clear");
mock.System.getTickCount=Date.now;
console.log("first frame after asynchronous clear restored");

// Kirikiri swaps the actual pages without changing the tags installed on them.
// Both bitmaps can be erased while the last glyph was drawn on the old front.
mock.ChromaSub.serial++;
const page = tag => ({...endLayer,__chromasubDrawTag:tag,pixels:{},__csSerial:-1});
const oldBack=page("back.text"), oldFore=page("fore.text");
for (const target of [oldBack,oldFore]) {
    emitRun(target,liveCn,135,latinAdvance);
    emitRun(target,liveJp,170.6,null);
    target.pixels={};
}
mock.csEachMessage0=cb=>{cb({textLayer:oldBack},"fore");cb({textLayer:oldFore},"back");};
glyphApi.tick();
assert.equal(oldBack.pixels["520,140"],0xFFFFFF,"visible page stayed blank after swap");
assert.equal(oldFore.pixels["520,140"],0xFFFFFF);
assert.notEqual(oldBack.__csRows,oldFore.__csRows);
mock.ChromaSub.serial++;
oldBack.pixels={};
glyphApi.tick();
assert.deepEqual(oldBack.pixels,{});
console.log("swapped pages restored independently without stale text");

// Duplicate redraws during streaming must not repaint the accumulated line.
mock.ChromaSub.serial++;
mock.ChromaSub.enabled = true;
mock.kag = {languageType: 1};
let paintCalls = 0;
mock.csSubtitlePaint = l => { paintCalls++; lines.length = 0; layout(l); };
mock.csSubtitleStreamPaint = l => mock.csSubtitlePaint(l);
const dupLayer = {font:{height:39}, fillRect(){}};
emit(dupLayer, 468, 135, "今", 255);
emit(dupLayer, 507, 135, "天", 255);
const afterNew = paintCalls;
emit(dupLayer, 468, 135, "今", 255);
emit(dupLayer, 507, 135, "天", 255);
assert.equal(paintCalls, afterNew);
assert.equal(lines.map(l => l.text).join(""), "今天");
console.log("duplicate stream redraws skipped");

// The live surface should only see completed frames, never a transparent clear.
let allocations=0, clears=0, commits=0;
const buffer={font:{height:39},fillRect(){lines.length=0;}};
mock.csMakeTempLayer=()=>{allocations++;return buffer;};
const screen={...dupLayer, fillRect(){clears++;},copyRect(x,y,src,sx,sy,w,h){
    assert.equal(src,buffer);
    assert.deepEqual([x,y,sx,sy,w,h],[280,75,280,75,1575,224]);
    assert.equal(lines.map(l=>l.text).join(""),"今天");
    commits++;
}};
layout(screen);
layout(screen);
assert.deepEqual([allocations,clears,commits],[1,0,2]);
console.log("buffer reused, only complete frames committed");

// A native bitmap clear after the frame handler must not erase the child.
// The other page needs the very same pixels before a crossfade, even if it
// never received a character callback of its own.
class TestBand {
    setSize() {}
    setImageSize() {}
    copyRect(x,y,src) { this.frame=src; }
}
mock.Layer=TestBand;
mock.csPresentBand=Function("global","Layer","int",paint+";return csPresentBand;")(mock,TestBand,Math.trunc);
const display={...dupLayer,width:1920,copyRect(){},fillRect(){this.nativeCleared=true;}};
const nextPage={width:1920,__csSerial:-1,fillRect(){}};
mock.kag.fore={messages:[{textLayer:display}]};
mock.kag.back={messages:[{textLayer:nextPage}]};
Function("global","Layer","int",paint+";return csSubtitlePaint;")(mock,TestBand,Math.trunc)(display);
display.fillRect();
for (const page of [display,nextPage]) {
    assert.equal(page.__csBand.visible,true);
    assert.equal(page.__csBand.frame,buffer);
    assert.equal(glyphApi.bandEmpty(page),false);
}
assert.equal(nextPage.__csRows,undefined);
console.log("native clear and crossfade preserve the presented subtitle");

// Reproduce the gap after the foreground message is cleared but before drawName.
const clearHooks=Function("global",stream+";return {csEndDialogue,csBindDialogueClear,csUnbindDialogueClear};")(mock);
Object.assign(mock,clearHooks);
const originalClear=function(n){assert.ok(this.textLayer);return n+1;};
const fore={textLayer:display,clear:originalClear}, back={textLayer:nextPage,clear:originalClear};
mock.kag.fore.messages=[fore];
mock.kag.back.messages=[back];
mock.csEachMessage0=cb=>{cb(fore,"fore");cb(back,"back");};
mock.ChromaSub.enabled=true;
mock.ChromaSub.serial=display.__csSerial;
glyphApi.remember(display);
for(const page of [fore,back]) {
    mock.csBindDialogueClear(page);
    mock.csBindDialogueClear(page);
}
assert.equal(back.clear(1),2);
fore.__csInProcessCh=true;
fore.clear(2);
assert.ok(display.__csBand.visible && nextPage.__csBand.visible);
fore.__csInProcessCh=false;
assert.equal(fore.clear(3),4);
glyphApi.tick();
assert.equal(mock.ChromaSub.holdSerial,-1);
assert.equal(mock.ChromaSub.bufferSerial,-1);
for(const page of [fore,back]) {
    assert.equal(page.textLayer.__csBand.visible,false);
    mock.csUnbindDialogueClear(page);
    assert.equal(page.clear,originalClear);
}
console.log("scene clear retires both pages before the next drawName");

// The shortcut changes this session only and replays both pages.
const toggleCode=source.slice(source.indexOf("global.ChromaSub.toggle ="),source.indexOf("global.ChromaSub.shutdown ="));
const calls=[];
const session={ChromaSub:{installed:true,enabled:true,cfg:{enabled:true},
    install(){calls.push("on");},restoreStyles(){calls.push("off");}},
    csLog(){},csEndDialogue(){calls.push("clear");},
    csEachMessage0(cb){for(const tag of ["fore","back"]) cb({redrawText(){calls.push(tag);}},tag);}};
Function("global",toggleCode.replace(/\bvoid\b/g,"undefined"))(session);
for(const enabled of [false,true,false,true]){
    session.ChromaSub.toggle();
    assert.equal(session.ChromaSub.enabled,enabled);
    assert.equal(session.ChromaSub.cfg.enabled,true);
    assert.deepEqual(calls.splice(0),["clear",enabled?"on":"off","fore","back"]);
}
console.log("session shortcut toggle and redraw passed");

// The game may place its name at the same height as the Japanese subtitle.
const positionCode=source.slice(source.indexOf("function csRestoreNameTop("),source.indexOf("function csUnwrapDrawText(")).replace(/\bvoid\b/g,"undefined");
const names=Function("global",positionCode+";return {place:csPositionName,restore:csRestoreNameTop};")(mock);
mock.csRestoreNameTop=names.restore;
mock.ChromaSub.enabled=true;
for(const main of [0,1,2]) for(const sub of [undefined,0,1,2]) {
    mock.kag={languageType:main,subLanguageType:sub};
    const parent={};
    const body={parent,width:1920,top:0};
    const label={parent,width:792,height:51,top:80,left:450};
    const message={nameLayer:label,textLayer:body};
    names.place(message);
    const adjusted=label.top;
    names.place(message);
    assert.equal(label.top,adjusted);
    assert.ok(label.top+label.height+8<=body.top+88);
    assert.equal(label.left,450);
    names.restore(label);
    assert.equal(label.top,80);
    for (const width of [1280,1920]) {
        body.width=width;
        label.top=width===1280?80:15;
        const native=label.top;
        names.place(message);
        assert.equal(label.top,native);
    }
}
console.log("speaker spacing and native position restoration passed");

// Exercise the same TJS persistence and cache invalidation code with memory files.
const hairCode=source.slice(source.indexOf("function csReadHairColors"),source.indexOf("function csSamplePortrait"))
    .replaceAll("%[]","{}").replaceAll(".count",".length").replaceAll(".add(",".push(")
    .replace(/\bvoid\b/g,"undefined").replaceAll(".substring(", ".substr(");
const files={saved:["#123456乙"]};
const hair={__csEditPath:"temp",__csHairPath:"saved",csIntToHex:n=>"#"+n.toString(16).padStart(6,"0"),
    ChromaSub:{enabled:true,currentKey:"甲",currentSpeaker:"甲",hairColor:0x778899,cache:{甲:1},
        cfg:{colorOverrides:{甲:"#abcdef"}}},
    csOnSpeaker(){this.painted=true;},csEachMessage0(){}};
Object.assign(hair,Function("global","Storages",hairCode+
    ";return {csReadHairColors,csLoadHairColors,csBeginHairEdit,csStageHairEdit,csFinishHairEdit,csOverrideColor};")
    (hair,{isExistentStorage:path=>path in files}));
try {
    Array.prototype.save=function(path){files[path]=[...this];};
    Array.prototype.load=function(path){this.push(...files[path]);};
    hair.csBeginHairEdit();
    assert.deepEqual(files.temp,["#778899甲"]);
    hair.csStageHairEdit(0x0080ff);
    files.saved=files.temp;
    hair.csFinishHairEdit();
    assert.equal(hair.csOverrideColor("甲"),"#0080ff");
    assert.equal(hair.csOverrideColor("乙"),"#123456");
    assert.deepEqual(hair.ChromaSub.cache,{});
    assert.ok(hair.painted);
    hair.painted=false;
    hair.ChromaSub.currentKey="乙";
    hair.csStageHairEdit(-1);
    files.saved=files.temp;
    hair.csFinishHairEdit();
    assert.equal(hair.csOverrideColor("甲"),"#abcdef");
    assert.equal(hair.csOverrideColor("乙"),"#123456");
    assert.equal(hair.painted,false);
} finally {
    delete Array.prototype.save;
    delete Array.prototype.load;
}
console.log("manual hair color persistence, speaker isolation and reset passed");

const paletteSource=source.slice(source.indexOf("function csPaletteForSpeaker("),source.indexOf("function csSaveLayerState("))
    .replace(/%\[([\s\S]*?)\];/g,"{$1};").replace(/\bvoid\b/g,"undefined");
const colorSource=source.slice(source.indexOf("function csSubtitleColor("),source.indexOf("function csScalarLength("));
const colors={ChromaSub:{outlineColor:0x121218,glowColor:0x7a7a88},csIsBlank:t=>!t.trim()};
const paletteApi=Function("global",paletteSource+colorSource+";return {csPaletteForSpeaker,csApplyPalette,csSubtitleColor};")(colors);
paletteApi.csApplyPalette(paletteApi.csPaletteForSpeaker("  "));
assert.equal(paletteApi.csSubtitleColor(),0);
assert.equal(colors.ChromaSub.glowColor,0);
paletteApi.csApplyPalette({outline:0x3a3f4a,glow:0xb8bcc8,narration:false});
assert.equal(paletteApi.csSubtitleColor(),0x883936);
console.log("black narration and named speaker fallback passed");
