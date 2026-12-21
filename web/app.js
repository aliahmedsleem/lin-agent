"use strict";
const $ = id => document.getElementById(id);
let key = "", history = [], busy = false;
const titles = {disk:"مساحة القرص", notes_count:"عدد الملاحظات"};

function note(message, error = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", error);
  $("status").hidden = !message;
}
async function api(path, body) {
  const res = await fetch("/api/" + path, {method:"POST", headers:{
    "Content-Type":"application/json","Authorization":"Bearer " + key
  }, body:JSON.stringify(body)});
  if (!res.ok) throw new Error((await res.json()).error || "تعذّر الطلب.");
  return res;
}
function go(view) {
  for (const button of $("nav").querySelectorAll("button")) {
    const active = button.dataset.view === view;
    $(button.dataset.view).hidden = !active;
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  $(view).querySelector("h2").focus();
  note("");
}
function row(value, label, handler) {
  const li = document.createElement("li"), content = document.createElement("bdi"), button = document.createElement("button");
  content.textContent = value;
  button.textContent = label;
  button.type = "button";
  button.className = "light";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try { await handler(); } catch (error) { note(error.message, true); }
    finally { button.disabled = false; }
  });
  li.append(content,button);
  return li;
}
async function state() {
  const data = await (await api("state",{})).json();
  $("mode").textContent = data.demo ? "وضع العرض بلا نموذج" : "نموذج محلي";
  $("notelist").replaceChildren(...data.notes.map(([id, body]) => row(body,"احذف", async () => {
    if (window.confirm("تحذف هالملاحظة من ذاكرة لين؟")) await act("forget",String(id));
  })));
  $("skilllist").replaceChildren(...data.skills.map(([name, action]) => row(name+" · "+titles[action],"شغّل",() => act("run",name))));
  renderContinuity(data);
  renderLessons(data.lessons);
}
async function act(action,value) {
  const data = await (await api("action",{action,value})).json();
  await state();
  note(data.message);
}
function bubble(text, role) {
  const p = document.createElement("p");
  p.className = "bubble " + role;
  p.dir = "auto";
  p.textContent = text;
  $("messages").append(p);
  $("messages").scrollTop = $("messages").scrollHeight;
  return p;
}
$("unlock").addEventListener("submit", async event => {
  event.preventDefault();
  key = $("key").value.trim();
  try {
    await state();
    $("key").value = "";
    $("locked").hidden = true;
    $("nav").hidden = false;
    go("chat");
  } catch (error) { key = ""; note(error.message, true); }
});
for (const button of $("nav").querySelectorAll("button")) {
  button.addEventListener("click",() => go(button.dataset.view));
}
$("clear").addEventListener("click", () => {
  if (busy) return;
  history = [];
  $("messages").replaceChildren();
  $("prompt").focus();
});
$("remember").addEventListener("submit", async event => {
  event.preventDefault();
  try { await act("remember",$("note").value.trim()); $("note").value = ""; }
  catch (error) { note(error.message,true); }
});
$("teach").addEventListener("submit", async event => {
  event.preventDefault();
  try { await act("teach",$("skillname").value+" "+$("action").value); $("skillname").value = ""; }
  catch (error) { note(error.message,true); }
});
$("send").addEventListener("submit", async event => {
  event.preventDefault();
  const text = $("prompt").value.trim();
  if (busy || !text) return;
  busy = true; $("submit").disabled = true; $("clear").disabled = true;
  $("prompt").value = ""; note("");
  bubble(text,"user");
  const answer = bubble("لحظة…","assistant");
  let accumulated = "", finished = false;
  function consume(line) {
    if (!line) return;
    const part = JSON.parse(line);
    if (part.error) throw new Error(part.error);
    if (part.done) finished = true;
    if (typeof part.lesson === "string") {
      const label = document.createElement("small");
      label.className = "lesson-marker";
      label.textContent = "استرجعت من تعليمك: " + part.lesson;
      answer.after(label);
    }
    if (typeof part.delta === "string") {
      accumulated += part.delta;
      answer.textContent = accumulated;
      $("messages").scrollTop = $("messages").scrollHeight;
    }
  }
  try {
    const r = await api("chat",{text,history:history.slice(-4)});
    const reader = r.body.getReader(), decoder = new TextDecoder();
    let buffer = "";
    try {
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        buffer += decoder.decode(chunk.value,{stream:true});
        const lines = buffer.split("\n");
        buffer = lines.pop();
        lines.forEach(consume);
      }
      buffer += decoder.decode();
      consume(buffer);
    } finally {
      if (!finished) await reader.cancel().catch(() => {});
    }
    if (!finished || !accumulated) throw new Error("ما وصل رد كامل.");
    history = [...history.slice(-2),{role:"user",content:text},{role:"assistant",content:accumulated.slice(0,1200)}];
  } catch (error) {
    answer.textContent = accumulated ? accumulated + "\n[الرد غير مكتمل]" : "ما اكتمل الرد.";
    note(error.message,true);
  } finally {
    busy = false; $("submit").disabled = false; $("clear").disabled = false;
    if (!$("chat").hidden) $("prompt").focus();
  }
});

function renderContinuity(data) {
  const p = data.profile;
  $("address").value = p.address;
  $("tone").value = p.tone;
  $("preferences").value = p.preferences;
  $("points").replaceChildren(...data.points.map(point => {
    const li = document.createElement("li"), body = document.createElement("div");
    const title = document.createElement("strong"), decision = document.createElement("p"), step = document.createElement("p");
    li.className = "point-row"; body.className = "point-body";
    title.textContent = point.title; decision.textContent = "آخر قرار: " + point.decision;
    step.textContent = "الخطوة الجاية: " + point.next_step;
    body.append(title,decision,step);
    const actions = document.createElement("div");
    actions.className = "point-actions";
    const edit = document.createElement("button"), remove = document.createElement("button");
    for (const item of [edit,remove]) { item.type = "button"; item.className = "light"; }
    edit.textContent = "تحديث"; remove.textContent = "حذف";
    edit.addEventListener("click", () => {
      $("pointTitle").value = point.title; $("pointDecision").value = point.decision;
      $("pointStep").value = point.next_step; $("pointDecision").focus();
    });
    remove.addEventListener("click", () => {
      if (window.confirm("تحذف نقطة المتابعة؟")) continuityAction({action:"remove",id:point.id});
    });
    actions.append(edit,remove); li.append(body,actions); return li;
  }));
}
async function continuityAction(payload) {
  try {
    const response = await (await api("continuity",payload)).json();
    await state(); note(response.message);
    return true;
  } catch (error) { note(error.message,true); return false; }
}
$("saveProfile").addEventListener("submit", async event => {
  event.preventDefault();
  await continuityAction({action:"profile",address:$("address").value,tone:$("tone").value,preferences:$("preferences").value});
});
$("savePoint").addEventListener("submit", async event => {
  event.preventDefault();
  if (await continuityAction({action:"checkpoint",title:$("pointTitle").value,decision:$("pointDecision").value,next_step:$("pointStep").value})) {
    event.target.reset();
  }
});

function renderLessons(data) {
  $("lessonList").replaceChildren(...data.map(item => {
    const kind = item.kind === "procedure" ? "خطوات مهارة" : "تصحيح رد";
    const li = row(kind+" · "+item.title+"\n"+item.text,"احذف",async () => {
      if (window.confirm("تحذف هذا التعليم؟")) await lessonAction({action:"remove",id:item.id});
    });
    li.classList.add("lesson-card");
    return li;
  }));
}
async function lessonAction(payload) {
  try {
    const result = await (await api("lesson",payload)).json();
    await state();
    note(result.message);
    return true;
  } catch (error) {
    note(error.message,true);
    return false;
  }
}
$("lessonKind").addEventListener("change", () => {
  $("lessonTrigger").required = $("lessonKind").value === "correction";
});
$("lessonForm").addEventListener("submit", async event => {
  event.preventDefault();
  if (await lessonAction({action:"save",kind:$("lessonKind").value,title:$("lessonTitle").value,
      trigger:$("lessonTrigger").value,text:$("lessonText").value})) {
    event.target.reset();
    $("lessonTrigger").required = true;
  }
});
