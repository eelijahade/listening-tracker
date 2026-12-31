// Tape, a chatbot that isn't really AI: a handful of rules reading data.json in the browser.
// It fumbles its words on purpose, but never the numbers.
function tape(d){
  const el=id=>document.getElementById(id), n=x=>Math.round(x).toLocaleString("en-GB"), h=m=>(m/60).toFixed(1).replace(".0","")+" hours";
  const any=a=>a[Math.floor(Math.random()*a.length)], c=d.config, plain=s=>s.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9 ]/g,"").trim();
  const day=k=>new Date(k+"T12:00:00Z").toLocaleDateString("en-GB",{day:"numeric",month:"long",timeZone:"UTC"});
  const today=new Intl.DateTimeFormat("en-CA",{timeZone:c.timezone}).format(new Date()), back=i=>{const x=new Date(today+"T12:00:00Z");x.setUTCDate(x.getUTCDate()-i);return x.toISOString().slice(0,10)};
  const sum=x=>x.faith+x.secular+x.untagged, last=d.weeks.at(-1), list=d.top_month, seen=d.updated.slice(0,10);
  const split=(w,when)=>w.total<1?`Nothing logged ${when}. Just hiss.`:`${h(w.total)} ${when}, and ${w.faith>=w.total-.5?"all of it was":h(w.faith)+" of that was"} about God.`;
  // edit distance, for artists typed badly
  const far=(a,b)=>{let r=[...Array(b.length+1).keys()];for(let i=1;i<=a.length;i++){const q=[i];for(let j=1;j<=b.length;j++)q[j]=Math.min(r[j]+1,q[j-1]+1,r[j-1]+(a[i-1]!=b[j-1]));r=q}return r[b.length]};
  function artist(q){
    const exact=list.filter(a=>q.includes(plain(a.artist))).sort((a,b)=>b.artist.length-a.artist.length)[0];if(exact)return[exact,true];
    const w=q.split(" ").filter(x=>x.length>3);let best=null,score=9;
    for(const a of list)for(const p of plain(a.artist).split(" ").filter(x=>x.length>3))for(const x of w){const f=far(x,p);if(f<=(p.length>6?2:1)&&f<score){best=a;score=f}}
    return best?[best,false]:null}
  const about=(a,sure)=>`${sure?"":`I'm going to assume you mean ${a.artist}. `}${n(a.minutes)} minutes of ${a.artist} in the last 30 days. ${a==list[0]?"Nobody has worn me out more.":`That's number ${list.indexOf(a)+1} on my label.`}`;
  const goal=()=>{const y=d.year,p=(have,t)=>have-t*d.year_elapsed,g=p(y.faith,c.target_faith_minutes),a=p(y.total,c.target_total_minutes),s=x=>`${n(Math.abs(x))} minutes ${x<0?"behind":"ahead"}`;
    return d.year_elapsed>0?`${n(y.faith)} of ${n(c.target_faith_minutes)} minutes about God, which is ${s(g)}. All music: ${n(y.total)} of ${n(c.target_total_minutes)}, ${s(a)}.`:`The ${c.target_year} count starts on 1 January. The goal is ${n(c.target_faith_minutes)} minutes about God, out of ${n(c.target_total_minutes)}.`};
  const onDay=(k,w)=>{const x=d.days[k];return x&&sum(x)?`${w}: ${n(sum(x))} minutes, ${x.faith>=sum(x)-1?"all":n(x.faith)} about God.`:k>seen?`${w} hasn't reached me yet. I was last updated on ${day(seen)}.`:`${w}: nothing recorded.`};
  const rules=[
    [/^(hi|hiya|hey|hello|yo|good (morning|evening|afternoon)|how far)\b/,()=>any(["Hello! Press play on a question.","Hey. Sorry about the hiss.","Hi! I was just rewinding."])],
    [/\b(thanks|thank you|cheers|nice one)\b/,()=>any(["Any time. I've got nowhere to be, I'm a cassette.","You're welcome. Mind my ribbon."])],
    [/\b(who|what) are you|your name|\breal\b|\bai\b|\bbot\b|robot|chatgpt|claude/,()=>"I'm Tape. Not real AI, just a few rules and this page's numbers. The numbers are right. Everything else about me is a bit chewed."],
    [/joke|funny|laugh/,()=>any(["I used to be big in the 80s. Now I'm 10 centimetres wide.","Why did the cassette go to therapy? Too much winding up.","I'd tell you a joke about streaming, but I'd have to be connected."])],
    [/yesterday/,()=>onDay(back(1),"Yesterday")],[/today/,()=>onDay(today,"Today")],
    [/best day|biggest day|record|longest day/,()=>{const k=Object.keys(d.days).sort((a,b)=>sum(d.days[b])-sum(d.days[a]))[0];return k?`${day(k)}, with ${n(sum(d.days[k]))} minutes. I was hot to the touch.`:"No days on me yet."}],
    [/target|goal|pace|track|ahead|behind|2027|year/,goal],
    [/recommend|suggest|what should|next/,()=>list.length?`I only know what's already on me. How about more ${any(list.slice(0,8)).artist}?`:"I'm blank. Play something and ask me again."],
    [/secular|worldly/,()=>{const w=last||d.this_week;return w.secular<1?`No secular music ${last?"last week":"so far this week"}.`:`${h(w.secular)} of secular music ${last?"last week":"so far this week"}.`}],
    [/last week/,()=>last?split(last,"last week"):"Last week isn't on this tape. I start with the first week of January."],
    [/rain|sleep|sleepy/,()=>`${n(d.sounds_year)} minutes of rain and sleep sounds this year. I don't count them. I do nod off to them.`],
    [/agree|listenbrainz|stats ?fm|accurate|trust/,()=>{const x=d.compare.at(-1),k=x&&x.checks[0];return k?`stats.fm says ${n(x.statsfm)} minutes for the last full week, and ${k.against} says ${n(k.against=="Spotify"?x.spotify:x.other)}. ${k.flag?"That's a big gap. Not my fault.":"Close enough for tape."}`:"I compare the two loggers after each full week. Nothing to compare yet."}],
    [/top|most|favou?rite|best|who|artist|played|playing/,()=>list.length?`${list[0].artist} on ${n(list[0].minutes)} minutes over the last 30 days${list[1]?`, then ${list[1].artist} on ${n(list[1].minutes)}`:""}${list[2]?` and ${list[2].artist} on ${n(list[2].minutes)}`:""}.`:"Nobody yet. I'm a blank tape."],
    [/week|hour|how much|how long|minute|god|faith|gospel|worship|listen/,()=>split(d.this_week,"so far this week")+(last?" "+split(last,"last week"):"")]];
  const lost=["That bit's been taped over. Try one of the buttons?","I heard \"mmrrrwwwb\". Could you ask about artists, weeks or targets?","My ribbon slipped. I only really know about the music on this page."];
  const chew=["Thrrrwwwp. Sorry, tape got chewed. Hang on.","Wait, that was side B. Rewinding.","Bzzzt. One second, wiping my heads."];
  function reply(s){const q=plain(s),a=artist(q);if(a)return about(...a);const f=rules.find(([r])=>r.test(q));return f?f[1]():any(lost)}
  const put=(s,who)=>{const p=document.createElement("p");p.className=who;p.textContent=s;el("log").append(p);el("log").scrollTop=1e6}, wait=ms=>new Promise(r=>setTimeout(r,ms));
  let asked=0,busy=Promise.resolve();
  const ask=s=>{put(s,"me");busy=busy.then(async()=>{asked++;await wait(450);
    if(asked%6==0){put("Clunk. End of side A. Flipping myself over.","it");await wait(1100)}
    else if(asked>1&&Math.random()<.25){put(any(chew),"it");await wait(1000)}
    put(reply(s),"it")})};
  el("chips").innerHTML=["Who's on top?","Am I on track?","This week?","Tell me a joke"].map(x=>`<button type="button">${x}</button>`).join("");
  el("chips").onclick=e=>{const b=e.target.closest("button");if(b)ask(b.textContent)};
  el("say").onsubmit=e=>{e.preventDefault();const s=el("q").value.trim();if(s){el("q").value="";ask(s)}};
  const shut=()=>{el("bot").hidden=true;el("ask").hidden=false;el("ask").focus()};
  el("ask").hidden=false;el("ask").onclick=()=>{el("ask").hidden=true;el("bot").hidden=false;if(!asked&&!el("log").children.length)put("Hi, I'm Tape. I know what's been playing here, and I'm a bit worn out. What do you want to know?","it");el("q").focus()};
  el("shut").onclick=shut;el("bot").onkeydown=e=>{if(e.key=="Escape")shut()};
}
