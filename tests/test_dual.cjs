/* Run the shared layout arithmetic with mocked drawing calls. */
const fs = require("node:fs");
const assert = require("node:assert/strict");
const source = fs.readFileSync(__dirname + "/../tjs/chromasub_runtime.tjs","utf8");
const paint = source.slice(source.indexOf("function csDualPaint("),source.indexOf("function csDualGlyph("))
    .replaceAll(".count",".length").replaceAll("!== void","!== undefined");
const lines = [];
const mock = {
    kag:{languageType:1},
    ChromaSub:{cfg:{outlineStrength:1.6,fontSize:0,mainLangFontScale:1.12,subLangFontScale:1.18}},
    csClamp:(x,a,b)=>Math.min(b,Math.max(a,x)),
    csDualColor:()=>0x883936,
    csDualLine:(_,text,y,size,stroke,color,cn)=>lines.push({text,y,size,stroke,color,cn})
};
const layout = Function("global","int",paint+";return csDualPaint;")(mock,Math.trunc);
let total=0;
function check(cn,jp,reverse=false) {
    const rows=[];
    for (let str of reverse?[jp,cn]:[cn,jp]) {
        for(let i=0;i<str.length;i+=42)
            rows.push({offset:i?26:0,chars:Array.from(str.slice(i,i+42))});
    }
    lines.length=0;
    mock.kag.languageType=reverse?0:1;
    layout({__csRows:rows,font:{height:26},fillRect(){}});
    assert.equal(lines.map(l=>l.text).join(""),jp+cn);
    assert.equal(lines.filter(l=>l.cn).map(l=>l.text).join(""),cn);
    let bottom=80;
    for (const l of lines) {
        assert.ok(l.text.length*l.size<=1350);
        assert.ok(l.y-l.stroke>=bottom);
        bottom=l.y+l.size+l.stroke;
    }
    assert.ok(bottom<=282,JSON.stringify({bottom,cn:cn.length,jp:jp.length}));
    total++;
}
for (let n of [5,29,30,31,43,46,56,70,81]) {
    for(let m of [6,39,45,52,83]) {
        for(let reverse of [false,true]) check("「"+"甲".repeat(n)+"」","「"+"あ".repeat(m)+"」",reverse);
    }
}
check("「"+"文".repeat(29)+"，还有下一句。」","「"+"あ".repeat(42)+"、続きです。」");
for (const line of lines) assert.ok(!"。，、」".includes(line.text[0]));
console.log(total+" dual layouts passed");

// Exercise the TJS duration wrapper with a stand-in for the message layer.
const stream = source.slice(source.indexOf("function csBindStream("),source.indexOf("function csHookMessageLayer("))
    .replaceAll(" incontextof ml", "").replace("(this.__csFadeTime incontextof this)(...)", "this.__csFadeTime(...arguments)")
    .replace(/\bvoid\b/g,"undefined");
const hooks = Function("global", stream+";return {bind:csBindStream,unbind:csUnbindStream};")(mock);
const original = function(t){ assert.equal(this,ml);return t+40; };
const ml = {calcChFadeTime:original,textLayer:{width:1920,__chromasubDrawWrapped:true}};
mock.ChromaSub.enabled=true;
mock.csDual=()=>true;
hooks.bind(ml);
const wrapped = ml.calcChFadeTime;
hooks.bind(ml);
assert.equal(ml.calcChFadeTime,wrapped);
assert.equal(ml.calcChFadeTime(10),0);
mock.ChromaSub.enabled=false;
assert.equal(ml.calcChFadeTime(10),50);
mock.ChromaSub.enabled=true;
mock.csDual=()=>false;
assert.equal(ml.calcChFadeTime(10),50);
mock.csDual=()=>true;
ml.textLayer.__chromasubDrawWrapped=false;
assert.equal(ml.calcChFadeTime(10),50);
hooks.unbind(ml);
assert.equal(ml.calcChFadeTime,original);
console.log("Streaming duration and restoration checks passed");
