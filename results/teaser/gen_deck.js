const pptxgen = require("pptxgenjs");
const p = new pptxgen();
p.layout = "LAYOUT_WIDE"; // 13.3 x 7.5
p.author = "CollisionGuard team";

const NAVY="11224A", NAVY2="1E3A6E", BLUE="2A78D6", ORANGE="EB6834", GREEN="1BAF7A";
const INK="0B0B0B", MUT="52514E", LT="EDEFF4", WHITE="FFFFFF", LINE="D8DCE6";
const HEAD="Cambria", BODY="Calibri";
const DIR=__dirname+"/";

function titlebar(s, t, speaker){
  s.addText(t, {x:0.6,y:0.42,w:11.0,h:0.8, isTextBox:true, margin:0, fontFace:HEAD, fontSize:34, bold:true, color:INK});
  s.addText([{text:"Speaker:  ",options:{color:MUT}},{text:speaker,options:{bold:true,color:NAVY2}}],
    {x:9.0,y:0.52,w:3.7,h:0.5, isTextBox:true, margin:0, align:"right", fontFace:BODY, fontSize:13});
}
function tag(s,x,y,w,txt,col){ // small label chip
  s.addShape(p.ShapeType.roundRect,{x,y,w,h:0.5,rectRadius:0.08,fill:{color:col}});
  s.addText(txt,{x,y,w,h:0.5,isTextBox:true,margin:0,align:"center",valign:"middle",fontFace:BODY,fontSize:14,bold:true,color:WHITE});
}

// ---------- Slide 1: Title (dark) ----------
let s=p.addSlide(); s.background={color:NAVY};
s.addText("CollisionGuard",{x:0.8,y:2.0,w:11.7,h:1.0,isTextBox:true,margin:0,fontFace:HEAD,fontSize:52,bold:true,color:WHITE});
s.addText("Do short coordination notes help parallel coding agents produce code that merges and passes tests?",
  {x:0.8,y:3.0,w:10.8,h:0.9,isTextBox:true,margin:0,fontFace:BODY,fontSize:20,color:LT});
s.addText([{text:"Progress Report  ·  CSE 572",options:{bold:true,color:WHITE}}],
  {x:0.8,y:4.05,w:10,h:0.4,isTextBox:true,margin:0,fontFace:BODY,fontSize:15,color:LT});
s.addText("Rhythm Arya  ·  Krish Patel  ·  Nishit Patel  ·  Jash Karangiya   —   Arizona State University",
  {x:0.8,y:6.55,w:11.7,h:0.4,isTextBox:true,margin:0,fontFace:BODY,fontSize:14,color:"AEB8D0"});
tag(s,0.8,5.0,2.0,"5-min talk",BLUE);

// ---------- Slide 2: The Problem (Rhythm) ----------
s=p.addSlide(); s.background={color:WHITE}; titlebar(s,"The Problem","Rhythm");
s.addText([
  {text:"Teams increasingly run several coding agents in parallel on one codebase.",options:{bullet:true,breakLine:true}},
  {text:"Hardest case: two agents build two features, isolated, with NO communication.",options:{bullet:true,breakLine:true}},
  {text:"Their patches must then merge and both still pass tests — today they often don't.",options:{bullet:true,breakLine:true}},
  {text:"We test one shared note (≤150 words), written by a planner BEFORE coding, that assigns each agent its files.",options:{bullet:true,breakLine:true}},
  {text:"Question: does the note make both features survive integration — and can we predict where it helps?",options:{bullet:true,bold:true}},
],{x:0.6,y:1.7,w:6.7,h:4.8,isTextBox:true,fontFace:BODY,fontSize:17,color:INK,paraSpaceAfter:12,lineSpacingMultiple:1.05});
// simple right-side diagram
const bx=8.0, bw=4.3;
s.addShape(p.ShapeType.roundRect,{x:bx,y:1.8,w:bw,h:0.85,rectRadius:0.06,fill:{color:LT},line:{color:BLUE,width:1.5}});
s.addText("Same repo + 2 feature requests",{x:bx,y:1.8,w:bw,h:0.85,isTextBox:true,margin:0,align:"center",valign:"middle",fontFace:BODY,fontSize:13,bold:true,color:NAVY2});
s.addShape(p.ShapeType.roundRect,{x:bx,y:3.0,w:2.0,h:0.8,rectRadius:0.06,fill:{color:BLUE}});
s.addText("Agent A",{x:bx,y:3.0,w:2.0,h:0.8,isTextBox:true,margin:0,align:"center",valign:"middle",fontFace:BODY,fontSize:14,bold:true,color:WHITE});
s.addShape(p.ShapeType.roundRect,{x:bx+2.3,y:3.0,w:2.0,h:0.8,rectRadius:0.06,fill:{color:ORANGE}});
s.addText("Agent B",{x:bx+2.3,y:3.0,w:2.0,h:0.8,isTextBox:true,margin:0,align:"center",valign:"middle",fontFace:BODY,fontSize:14,bold:true,color:WHITE});
s.addText("no messages",{x:bx,y:3.85,w:bw,h:0.3,isTextBox:true,margin:0,align:"center",fontFace:BODY,fontSize:11,italic:true,color:MUT});
s.addShape(p.ShapeType.roundRect,{x:bx+1.05,y:4.35,w:2.2,h:0.75,rectRadius:0.06,fill:{color:NAVY2}});
s.addText("merge + test",{x:bx+1.05,y:4.35,w:2.2,h:0.75,isTextBox:true,margin:0,align:"center",valign:"middle",fontFace:BODY,fontSize:13,bold:true,color:WHITE});
s.addText("✓ both features work   or   ✗ conflict / broken",{x:bx,y:5.3,w:bw,h:0.5,isTextBox:true,margin:0,align:"center",fontFace:BODY,fontSize:12,color:INK});

// ---------- Slide 3: Dataset (Nishit) ----------
s=p.addSlide(); s.background={color:WHITE}; titlebar(s,"Dataset","Nishit");
s.addText("CooperBench 0.0.29 — paired feature tasks with hidden test suites, two agents per task, no-messaging setting.",
  {x:0.6,y:1.65,w:12.1,h:0.6,isTextBox:true,margin:0,fontFace:BODY,fontSize:17,color:INK});
const stats=[["46","eligible task pairs",BLUE],["10","real repositories",NAVY2],["276","trials / model (46×2×3)",ORANGE],["5","worker models run",GREEN]];
stats.forEach((st,i)=>{const x=0.6+i*3.05;
  s.addShape(p.ShapeType.roundRect,{x,y:2.6,w:2.75,h:2.0,rectRadius:0.1,fill:{color:LT}});
  s.addText(st[0],{x,y:2.8,w:2.75,h:1.0,isTextBox:true,margin:0,align:"center",fontFace:HEAD,fontSize:48,bold:true,color:st[2]});
  s.addText(st[1],{x:x+0.1,y:3.85,w:2.55,h:0.6,isTextBox:true,margin:0,align:"center",fontFace:BODY,fontSize:13,color:INK});});
s.addText([
  {text:"Flash subset of 50 pairs; 4 Typst pairs excluded (container memory). ",options:{}},
  {text:"Repos include Flask click & jinja, Pillow, Outlines, tiktoken, dspy. Each condition = note vs no-note, 3 reps. Inference via ASU AI gateway.",options:{}},
],{x:0.6,y:5.0,w:12.1,h:1.4,isTextBox:true,fontFace:BODY,fontSize:15,color:MUT,lineSpacingMultiple:1.1});

// ---------- Slide 4: Evaluation Metrics (Krish) ----------
s=p.addSlide(); s.background={color:WHITE}; titlebar(s,"Evaluation Metrics","Krish");
s.addText("Primary metric — strict joint success (all four, or it's a zero):",
  {x:0.6,y:1.7,w:12,h:0.5,isTextBox:true,margin:0,fontFace:BODY,fontSize:17,bold:true,color:INK});
const steps=["Both patches apply","Clean raw git merge","Suite A passes","Suite B passes"];
steps.forEach((t,i)=>{const x=0.6+i*3.0;
  s.addShape(p.ShapeType.roundRect,{x,y:2.4,w:2.7,h:0.95,rectRadius:0.08,fill:{color:BLUE}});
  s.addText(t,{x,y:2.4,w:2.7,h:0.95,isTextBox:true,margin:0,align:"center",valign:"middle",fontFace:BODY,fontSize:14,bold:true,color:WHITE});
  if(i<3) s.addText("→",{x:x+2.68,y:2.4,w:0.34,h:0.95,isTextBox:true,margin:0,align:"center",valign:"middle",fontFace:BODY,fontSize:22,bold:true,color:MUT});});
s.addText([
  {text:"Paired effect:  per pair, success(note) − success(no-note), averaged; 95% bootstrap CI resampling whole repositories.",options:{bullet:true,breakLine:true}},
  {text:"Infrastructure failures (timeouts) = missing, never counted as coding failures.",options:{bullet:true,breakLine:true}},
  {text:"Each patch also tested ALONE on the base repo → separates a coordination failure from a model that couldn't write the feature.",options:{bullet:true,breakLine:true}},
  {text:"Selector metric: policy value of a note budget vs. random allocation (+ pairs it wrongly helps/harms).",options:{bullet:true}},
],{x:0.6,y:3.8,w:12.1,h:3.0,isTextBox:true,fontFace:BODY,fontSize:16,color:INK,paraSpaceAfter:12,lineSpacingMultiple:1.05});

// ---------- Slide 5: Preliminary Results — the effect (Rhythm) ----------
s=p.addSlide(); s.background={color:WHITE}; titlebar(s,"Preliminary Results — one note, opposite effects","Rhythm");
s.addImage({path:DIR+"model_effects.png", x:0.5, y:1.55, w:9.4, h:4.86}); // 2400x1240 -> keep ratio
s.addText([
  {text:"Effect depends on the model:",options:{bold:true,breakLine:true,color:INK}},
  {text:"DeepSeek +25 pp, GLM +8.7 pp — both significant.",options:{bullet:true,breakLine:true,color:BLUE}},
  {text:"Kimi, the strongest coder, gets worse: −13 pp.",options:{bullet:true,breakLine:true,color:ORANGE}},
  {text:"That variation is the finding.",options:{bold:true,italic:true,color:INK}},
],{x:10.1,y:2.1,w:2.9,h:3.6,isTextBox:true,fontFace:BODY,fontSize:15,color:INK,paraSpaceAfter:10,lineSpacingMultiple:1.05});

// ---------- Slide 6: Why + method (Jash) ----------
s=p.addSlide(); s.background={color:WHITE}; titlebar(s,"Why it happens — and our method","Jash");
s.addImage({path:DIR+"collisionguard_teaser.png", x:0.5, y:1.6, w:8.0, h:5.0}); // 3200x2000 ratio 1.6
s.addText([
  {text:"Mechanism",options:{bold:true,breakLine:true,color:NAVY2,fontSize:17}},
  {text:"Conflicts are ~0% when the two patches don't overlap, ~70% when they do. The note helps as much as it pulls edits apart.",options:{breakLine:true}},
],{x:8.8,y:1.75,w:4.1,h:2.1,isTextBox:true,fontFace:BODY,fontSize:14,color:INK,paraSpaceAfter:8,lineSpacingMultiple:1.05});
s.addShape(p.ShapeType.roundRect,{x:8.8,y:4.0,w:4.1,h:2.5,rectRadius:0.1,fill:{color:LT}});
s.addText([
  {text:"CollisionGuard (our method)",options:{bold:true,breakLine:true,color:NAVY2,fontSize:16}},
  {text:"Probe each agent's plan with & without the note, before coding; rank pairs by predicted change.",options:{breakLine:true,fontSize:13}},
],{x:9.0,y:4.15,w:3.7,h:1.3,isTextBox:true,margin:0,fontFace:BODY,fontSize:13,color:INK,paraSpaceAfter:6,lineSpacingMultiple:1.03});
s.addText([{text:"+5.9 pp",options:{bold:true,fontSize:30,color:GREEN}},{text:"  vs random note budget",options:{fontSize:13,color:INK}}],
  {x:9.0,y:5.5,w:3.7,h:0.5,isTextBox:true,margin:0,fontFace:BODY});
s.addText("DeepSeek, 25% budget · CI [+0.7, +11.1] · 0 harmed pairs",{x:9.0,y:6.0,w:3.7,h:0.4,isTextBox:true,margin:0,fontFace:BODY,fontSize:11,italic:true,color:MUT});

p.writeFile({fileName: DIR+"CollisionGuard_progress.pptx"}).then(f=>console.log("wrote",f));
