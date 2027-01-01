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
Object.assign(mock,Function("global",modes+";return {csSecondary,csStyledMode,csFontFace}")(mock));
Object.assign(mock, Function("global","int", paint+";return {csGlyphEntryText,csGlyphEntryX,csRowText,csStoreGlyph,csSubtitleWrap,csSubtitleLayout};")(mock,Math.trunc));
const layout = Function("global","int",paint+";return csSubtitlePaint;")(mock,Math.trunc);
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
    let bottom=80;
    for (const l of lines) {
        assert.ok(l.text.length*l.size<=1350);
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

// Exercise the TJS duration wrapper with a stand-in for the message layer.
const stream = source.slice(source.indexOf("function csBindStream("),source.indexOf("function csHookMessageLayer("))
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
const glyphApi=Function("global","int",glyphCode+";return {emit:csSubtitleGlyph,restore:csRestoreSubtitleLayer,bandEmpty:csSubtitleBandEmpty,remember:csRememberHold};")(mock,Math.trunc);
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
        if(dual) emit(body,468+i*step,170.6,glyphs[sub],255);
        assert.equal(lines.map(l=>l.text).join(""),(dual?glyphs[sub].repeat(i+1):"")+text.slice(0,i+1));
    }
}
console.log("12 incremental language modes passed");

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
