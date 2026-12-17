"use strict";

const settingsTabs = {
  "Geral": "settings", "Transcrição": "activity", "Modelos de IA": "sparkles", "Modelos de Notas": "note",
  "Prompts rápidos": "text", "Gravação": "mic", "Servidor MCP": "globe", "Atualizações": "update"
};
const providers = [
  ["auto","Automático (melhor disponível)"],["groq","Groq (Gratuito · Rápido)"],["gemini","Google Gemini"],
  ["openai","OpenAI / Compatível"],["anthropic","Anthropic (Claude)"],["ollama","Ollama (Local)"]
];
const providerLabels = {groq:"Groq",gemini:"Gemini",openai:"OpenAI",anthropic:"Claude",ollama:"Ollama"};
const engines = [
  ["local","Whisper Local (offline, gratuito)"],["groq","Groq Whisper API (gratuito · ultrarrápido)"],
  ["openai","OpenAI Whisper API"],["openrouter","OpenRouter STT API"]
];
const engineLabels = {local:"Whisper Local",groq:"Groq STT",openai:"OpenAI STT",openrouter:"OpenRouter STT"};
const modelList = [
  ["tiny.en","Tiny (inglês) — mais rápido","75 MB"],["base.en","Base (inglês) — recomendado","142 MB"],
  ["small.en","Small (inglês) — mais preciso","466 MB"],["large-v3-turbo","Large v3 Turbo — multilíngue","1,5 GB"],
  ["base","Base — multilíngue","142 MB"],["tiny","Tiny — multilíngue","75 MB"],["small","Small — multilíngue","466 MB"]
];
const zoomSteps = [85,90,100,110,125,140,160,180,200];

async function saveSetting(patch,keys) {
  state.data.settings=await api("settings",{patch,keys});
  theme();home();updateComposers();
}

function card(container,title=""){
  const box=el("div",null,"setting-card");
  if(title)box.append(el("h4",title));
  container.append(box);
  return box;
}
function settingField(container,label,control,compact=false,description=""){
  const field=el("label",null,"setting"+(compact?" compact":""));
  const caption=el("span",label);
  if(description)caption.append(el("small",description));
  field.append(caption,control);container.append(field);return control;
}
function selectField(container,label,items,value,change,compact=false,description=""){
  const field=el("select");
  choices(field,items,value);
  field.onchange=()=>run(()=>change(field.value));
  return settingField(container,label,field,compact,description);
}
function textField(container,label,value,save){
  const field=el("input");
  field.value=value ?? "";
  field.onchange=()=>run(()=>save(field.value.trim()));
  return settingField(container,label,field);
}
function checkField(container,label,key,description="",redraw=false){
  const field=el("input");
  field.type="checkbox";field.checked=state.data.settings[key];
  const line=el("label",null,"check"), caption=el("span");
  caption.append(el("strong",label));
  if(description)caption.append(el("small",description));
  line.append(field,caption);container.append(line);
  field.onchange=()=>run(async()=>{
    try{await saveSetting({[key]:field.checked});if(redraw)await settingsSection(state.section);}
    catch(error){field.checked=!field.checked;throw error;}
  });
  return field;
}
function buttonRow(container,...buttons){
  const row=el("div",null,"settings-actions");
  row.append(...buttons);container.append(row);return row;
}
function keysField(container,key){
  const {keyCounts,sharedKeys,keyRevision:revision}=state.data.settings;
  const shared=key.startsWith("stt_") && sharedKeys[key.slice(4)];
  const source=shared||key, count=keyCounts[source]||0, section=state.section;
  const box=el("div",null,"key-fields");
  box.append(el("strong","Chaves de API · "+count));
  if(shared)box.append(el("p","Chaves compartilhadas com "+providerLabels[source]+" em Modelos de IA. Editar ou excluir afeta ambos. Adicione uma chave para usar uma lista própria na transcrição."));
  async function change(operation,index,value){
    await api("keyItem",{key:operation==="add"?key:source,operation,index,value,revision});
    await refresh();
    if(state.section===section)await settingsSection(section);
    toast("Chaves atualizadas.");
  }
  function editor(row,index){
    const adding=index===undefined, field=el(adding?"textarea":"input");
    if(adding){field.rows=2;field.className="secret-input";}
    else field.type="password";
    field.placeholder=adding?"Uma chave por linha":"Digite a nova chave";
    field.autocomplete="off";field.spellcheck=false;
    field.setAttribute("aria-label",field.placeholder);
    row.replaceChildren(field);
    buttonRow(row,action("Salvar",()=>change(adding?"add":"edit",index,field.value)),
      action("Cancelar",()=>adding?row.remove():render(row,index)));
    field.focus();
  }
  function render(row,index){
    const input=el("input");
    input.readOnly=true;input.value="********";input.spellcheck=false;
    input.setAttribute("aria-label","Chave "+(index+1));
    const toggle=action("Mostrar",async()=>{
      if(toggle.disabled)return;
      const show=toggle.textContent==="Mostrar";
      toggle.disabled=true;
      try{
        input.value=show?await api("keyItem",{key:source,operation:"show",index,revision}):"********";
        toggle.textContent=show?"Ocultar":"Mostrar";
      }finally{toggle.disabled=false;}
    });
    row.replaceChildren(input);
    buttonRow(row,toggle,action("Editar",()=>editor(row,index)),action("Excluir",()=>{
      if(confirm("Excluir a chave "+(index+1)+(shared?" da transcrição e dos modelos de IA":"")+"?"))return change("delete",index);
    },"danger"));
  }
  for(let i=0;i<count;i++){
    const row=el("div",null,"key-row");box.append(row);render(row,i);
  }
  container.append(box);
  const draft=el("div",null,"key-row");
  const actions=buttonRow(box,action("Adicionar chave",()=>{
    if(!draft.isConnected){box.insertBefore(draft,actions);editor(draft);}
    else draft.firstChild.focus();
  }));
  return actions;
}
async function showSettings(section=state.section){
  if(state.data?.nativeSettings && !document.documentElement.classList.contains("settings-window")){
    await flush();
    await api("openSettings",{section});
    return;
  }
  await flush();await refresh();
  if(!$("settings").open){
    if(document.documentElement.classList.contains("settings-window"))$("settings").show();
    else $("settings").showModal();
  }
  await settingsSection(section);
}
async function selectLibrary(mode){
  await flush();
  const data=await api("library",{mode});
  if(!data)return;
  state.id=state.doc=null;state.data=data;
  page("home");await refresh();
}
async function showSetup(){
  const dialog=$("setup");
  if(!dialog.open)dialog.showModal();
  const content=$("setup-content");content.replaceChildren();
  const mic=card(content,"Microfone");
  mic.append(el("p","Sua voz aparece como “Meu microfone” na transcrição."));
  buttonRow(mic,action("Ajustes de Microfone",()=>api("privacy")));
  const system=card(content,"Áudio do sistema");
  checkField(system,"Capturar o áudio do sistema","systemAudio","O áudio do computador aparece como “Áudio computador”.");
  if(isMac)buttonRow(system,action("Permitir áudio do sistema",()=>api("screenPrivacy")));
  const ai=card(content,"IA para aprimoramento (opcional)");
  ai.append(el("p","Configure um provedor local ou na nuvem para gerar resumos e fazer perguntas sobre a reunião."));
  buttonRow(ai,action("Configurar IA…",()=>showSettings("Modelos de IA")));
  content.append(el("p","Os arquivos seguem a pasta escolhida. A transcrição ou a IA na nuvem enviam áudio ou texto ao provedor configurado.","setup-privacy"));
}

async function showLibrarySetup(){
  const dialog=$("library-setup"), container=$("library-setup-options");
  if(!dialog.open)dialog.showModal();
  container.replaceChildren();
  const destination=card(container,"Pasta de gravações");
  destination.append(el("p",state.data.root));
  const update=async mode=>{await selectLibrary(mode);await showLibrarySetup();};
  const buttons=buttonRow(destination,action("Escolher pasta…",()=>update("open"),"","save"));
  if(state.data.cloudLibrary)buttons.append(action("Usar OneDrive",()=>update("cloud")));
  const transfer=card(container,"Histórico existente");
  transfer.append(el("p","Se você já usava o anotAI, copie a pasta da biblioteca e selecione-a para importar as reuniões."));
  buttonRow(transfer,action("Importar biblioteca…",()=>update("import")));
}

function quickPromptsSection(box, prompts){
  const save=async next=>{
    await saveSetting({quickPrompts:next});
    await settingsSection("Prompts rápidos");
  };
  const edit=existing=>{
    const heading=box.querySelector("h3");
    box.replaceChildren(heading);
    const row=card(box,existing?"Editar prompt":"Novo prompt");
    const form=el("form"), title=el("input"), question=el("textarea");
    title.required=question.required=true;
    title.value=existing?.title || "";
    question.rows=3;
    question.value=existing?.prompt || "";
    settingField(form,"Nome",title);
    settingField(form,"Pergunta",question);
    const submit=el("button","Salvar prompt","primary main-action");
    submit.type="submit";
    buttonRow(form,submit,action("Cancelar",()=>settingsSection("Prompts rápidos")));
    form.onsubmit=event=>{
      event.preventDefault();
      run(async()=>{
        const next={id:existing?.id || Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-"),
          title:title.value.trim(),prompt:question.value.trim()};
        submit.disabled=true;
        try{await save(existing?prompts.map(p=>p.id===next.id?next:p):[...prompts,next]);}
        finally{submit.disabled=false;}
      });
    };
    row.append(form);
    title.focus();
  };
  buttonRow(box,action("Novo prompt",()=>edit(null),"main-action","plus"));
  for(const prompt of prompts){
    const row=card(box,prompt.title);
    row.append(el("p",prompt.prompt));
    buttonRow(row,action("Editar",()=>edit(prompt)),action("Excluir",async()=>{
      if(!confirm(`Excluir “${prompt.title}”?`))return;
      const buttons=[...box.querySelectorAll("button")];
      buttons.forEach(button=>button.disabled=true);
      try{await save(prompts.filter(p=>p.id!==prompt.id));}
      finally{buttons.forEach(button=>button.disabled=false);}
    },"danger"));
  }
  if(!prompts.length)box.append(el("p","Nenhum prompt rápido salvo.","muted"));
}

async function settingsSection(section){
  const box=$("settings-content"), changed=box.dataset.section!==section;
  const top=changed?0:box.scrollTop;
  box.dataset.section=section;
  box.classList.remove("changing");
  if(changed){void box.offsetHeight;box.classList.add("changing");}
  await renderSection(section);
  if(state.section===section)box.scrollTop=top;
}
async function renderSection(section){
  state.section=section;
  const nav=$("settings-nav"), box=$("settings-content"), s=state.data.settings;
  const titles={"Gravação":"Gravação e Áudio","Servidor MCP":"Servidor MCP (Model Context Protocol)"};
  if(!nav.childElementCount){
    for(const [title,glyph] of Object.entries(settingsTabs)){
      const button=action(title,()=>settingsSection(title),"",glyph);
      button.dataset.section=title;
      nav.append(button);
    }
  }
  for(const button of nav.children){
    const active=button.dataset.section===section;
    button.classList.toggle("selected",active);
    button.setAttribute("aria-pressed",String(active));
  }
  box.replaceChildren(el("h3",titles[section] || section));box.scrollTop=0;
  const select=(parent,label,key,items,convert=v=>v,compact=false,description="")=>
    selectField(parent,label,items,s[key],async value=>{
      await saveSetting({[key]:convert(value)});await settingsSection(section);
    },compact,description);
  const text=(parent,label,key)=>textField(parent,label,s[key],v=>saveSetting({[key]:v}));
  if(section==="Geral"){
    const general=card(box);
    const theme=el("div",null,"segmented");
    const themes=[["light","Claro (padrão)"],["dark","Escuro"],["auto","Automático (sistema)"]];
    for(const [mode,label] of themes)theme.append(action(label,async()=>{
      await saveSetting({theme:mode});await settingsSection(section);
    },s.theme===mode?"selected":""));
    general.append(el("h4","Tema da interface"),theme,el("hr"));
    checkField(general,"Aprimorar e gerar título automaticamente ao parar a gravação","autoEnhance",
      "Depois dos últimos blocos de transcrição, o app gera o Resumo por IA e pode renomear a reunião.");
    general.append(el("hr"),el("h4","Pasta de gravações"),el("p",state.data.meetingsPath || state.data.root));
    buttonRow(general,action("Alterar pasta…",()=>menu("Pasta de gravações",[
      ["Abrir outra biblioteca",async()=>{await selectLibrary("open");await settingsSection(section);}],
      ["Copiar histórico para outra pasta",async()=>{await selectLibrary("copy");await settingsSection(section);}],
      ["Importar biblioteca existente",async()=>{await selectLibrary("import");await settingsSection(section);}]
    ])), action("Restaurar padrão…",async()=>{await selectLibrary("default");await settingsSection(section);}),
      action(isMac?"Abrir no Finder":"Abrir no Explorador",()=>api("open")));
    general.append(el("hr"),el("h4","Tamanho do texto e zoom"),el("p",isMac?"Ajuste o zoom com ⌘+, ⌘− e ⌘0.":"Ajuste textos e controles em todo o app com Ctrl++, Ctrl+- e Ctrl+0."));
    const step=async n=>{await zoom(n);await settingsSection(section);};
    const zoomRow=buttonRow(general,action("−",()=>step(-1)));
    select(zoomRow,"Zoom da interface","zoom",zoomSteps.map(n=>[n,n+"%"]),Number);
    zoomRow.append(action("+",()=>step(1)),action("Restaurar padrão",()=>step(0)));
    buttonRow(box,action("Encerrar anotAI completamente",()=>window.requestQuit()));
  }else if(section==="Prompts rápidos"){
    quickPromptsSection(box,s.quickPrompts);
  }else if(section==="Gravação"){
    checkField(card(box),"Mostrar controle flutuante durante a gravação","floating",
      "Pause, pare e faça anotações rápidas sobre as outras janelas.");
    const capture=card(box);
    checkField(capture,isMac?"Capturar áudio do sistema":"Capturar áudio do sistema (WASAPI)","systemAudio","Registra os outros participantes como “Áudio computador”.");
    checkField(capture,"Cancelamento de eco","echoCancellation","Reduz o áudio da saída que chega ao microfone.");
    checkField(capture,"Exibir lembrete personalizado ao gravar","showConsent",
      "O aviso sobre a captura e o processamento do áudio continua visível durante a gravação.",true);
    if(s.showConsent)text(capture,"Lembrete de gravação","consent");
    const permissions=card(box,"Permissões e dispositivos");
    buttonRow(permissions,action("Ajustes de Microfone",()=>api("privacy")),action("Ajustes de Som",()=>api("soundSettings")));
    if(isMac)buttonRow(permissions,action("Permitir áudio do sistema",()=>api("screenPrivacy")));
    try{
      const devices=await api("devices");
      if(state.section!==section)return;
      for(const [key,label,items] of [["micDevice","Microfone (Meu microfone)",devices.mics],["systemDevice","Saída de áudio (Áudio computador)",devices.loops]]){
        if(isMac && key==="systemDevice")continue;
        select(permissions,label,key,[["","Padrão do sistema"],...items.map(i=>[i.id,i.name])],v=>v===""?null:Number(v),true);
      }
    }catch(error){if(state.section===section)permissions.append(el("p","Dispositivos indisponíveis. "+error.message));}
  }else if(section==="Transcrição"){
    const engine=card(box);
    engine.classList.add("narrow");
    select(engine,"Motor de transcrição","engine",engines);
    const speech=card(box);
    select(speech,"Idioma da fala","language",[["pt","Português (Brasil)"],["en","Inglês"],["es","Espanhol"],["auto","Detectar automaticamente"]],v=>v,true,
      "Português melhora a precisão tanto no Whisper local quanto na nuvem.");
    if(s.engine==="local"){
      const intervals=[[12,"12 s (rápido)"],[20,"20 s (padrão)"],[30,"30 s"],[45,"45 s (mais contexto)"]];
      if(!intervals.some(([seconds])=>seconds===s.interval))intervals.push([s.interval,s.interval+" s"]);
      select(speech,"Tamanho do bloco local","interval",intervals,Number,true,
        "Intervalo de corte para atualizar a transcrição ao vivo.");
    }else{
      select(speech,"Frequência de envio","cloudInterval",[[12,"12 s (padrão)"],[30,"30 s"],[60,"1 min"],[120,"2 min"],[300,"5 min"],[480,"8 min"]],Number,true);
      const provider=card(box,"Configuração da API ("+engineLabels[s.engine]+")");
      text(provider,"Modelo de transcrição","stt_"+s.engine+"Model");
      const tests=keysField(provider,"stt_"+s.engine);
      tests.append(action("Testar chave(s)",async()=>toast(await api("testSTT"))));
      if(s.engine==="openrouter")tests.append(action("Listar modelos",async()=>chooseModel("openrouter","stt_openrouterModel")));
      checkField(provider,"Usar Whisper local como reserva automática","fallback", "", true);
    }
    if(s.engine==="local"||s.fallback){
      const cli=card(box,s.engine==="local"?"Mecanismo Whisper Local (whisper-cli)":"Reserva Local (whisper-cli + modelos ggml)");
      cli.append(el("p",state.data.whisperPath? "whisper-cli encontrado em "+state.data.whisperPath:"whisper-cli não encontrado."));
      text(cli,"Caminho personalizado do whisper-cli (opcional)","whisperPath");
    }
    if(s.engine==="local"||s.fallback||state.data.downloadedModels.length){
      const list=card(box,"Modelos Whisper Locais (ggml)");
      if(!state.data.models.includes(s.model))list.append(el("p","O modelo selecionado ainda não está instalado.","danger"));
      for(const [model,label,size] of modelList){
        const row=el("div",null,"model-row"), control=el("input"), description=el("span");
        control.type="radio";control.name="whisper-model";control.checked=s.model===model;control.setAttribute("aria-label",label);
        control.onchange=()=>run(async()=>{await saveSetting({model});await settingsSection(section);});
        description.append(el("strong",label),el("small","ggml-"+model+".bin · "+size));
        row.append(control,description);
        const installed=state.data.models.includes(model);
        if(state.data.downloadedModels.includes(model)){
          const controls=buttonRow(row,el("span","Instalado","small installed"),action("Excluir",async()=>{
            if(!confirm("Excluir o modelo "+label+" deste perfil?"))return;
            const message=await api("modelDelete",{model});
            await refresh();
            if(state.section===section)await settingsSection(section);
            toast(message);
          },"danger"));
          controls.classList.add("model-controls");
        }else if(installed)row.append(el("span","Incluído no app","small installed"));
        else row.append(action("Baixar",async()=>{
          await api("model",{model});await refresh();
          if(state.section===section)await settingsSection(section);
          toast("Modelo instalado.");
        }));
        list.append(row);
      }
      const progress=el("p");progress.id="download-status";
      const cancel=action("Cancelar download",()=>api("modelCancel"));cancel.id="download-cancel";cancel.hidden=true;
      buttonRow(list,progress,cancel);
    }
  }else if(section==="Modelos de IA"){
    select(card(box),"Provedor de IA", "provider",providers);
    const order=s.provider==="auto"?["groq","gemini","openai","anthropic","ollama"]:[s.provider];
    for(const p of order){
      const cfg=card(box,providerLabels[p]);
      if(p==="ollama"||p==="openai")textField(cfg,"URL base",s[p+"URL"],v=>saveSetting({[p+"URL"]:v}));
      textField(cfg,"Modelo",s[p+"Model"],v=>saveSetting({[p+"Model"]:v}));
      const options=p==="ollama"?buttonRow(cfg):keysField(cfg,p);
      options.append(action(p==="ollama"?"Testar conexão":"Testar chave(s)",async()=>toast(await api("testAI",{provider:p}))));
      if(p==="ollama")options.append(action("Listar modelos",()=>chooseModel("ollama","ollamaModel")));
    }
  }else if(section==="Modelos de Notas"){
    const custom=card(box,"Modelos personalizados");
    const edit=async t=>{
      const name=await enter(t?"Editar modelo":"Criar novo modelo","Nome",t?.name||"");
      if(!name?.trim())return;
      const description=await enter("Modelo de notas","Descrição",t?.description||"");
      if(description===null)return;
      const headings=await enter("Seções do resumo","Uma seção por linha. Use “Título | Instrução” para acrescentar detalhes.",
        t?.sections.map(x=>x.title+(x.hint?" | "+x.hint:"")).join("\n")||"");
      if(headings===null)return;
      await api("template",{id:t?.id,name,headings,description});await refresh();await settingsSection(section);
    };
    buttonRow(custom,action("Criar novo modelo",()=>edit(null),"","plus"));
    for(const t of state.data.templates.filter(x=>!x.isBuiltin)){
      custom.append(el("h4",t.name),el("p",t.description || t.sections.map(x=>x.title).join(" · ")));
      buttonRow(custom,action("Editar",()=>edit(t)),action("Excluir",async()=>{
        if(confirm("Excluir este modelo personalizado?")){
          await api("template",{id:t.id,name:"",headings:""});await refresh();await settingsSection(section);
        }
      }));
    }
    const builtin=card(box,"Modelos incluídos");
    for(const t of state.data.templates.filter(x=>x.isBuiltin)){
      builtin.append(el("h4",t.name),el("p",t.description || t.sections.map(x=>x.title).join(" · ")));
    }
  }else if(section==="Servidor MCP"){
    const connection=await api("mcpConfig");
    if(state.section!==section)return;
    box.append(el("p","Conecte seus assistentes às reuniões, transcrições e gravações do anotAI."));
    const status=card(box,connection.running?"Servidor MCP Ativo":"Servidor MCP Inativo");
    if(connection.running)status.append(el("p","Ouvindo em "+connection.address+" · Conexões ativas: "+connection.clients));
    checkField(status,"Habilitar Servidor MCP no aplicativo","mcpEnabled","",true);
    if(connection.running)buttonRow(status,action("Reiniciar",async()=>{await api("mcpRestart");await settingsSection(section);}));
    const security=card(box,"Configurações de Rede e Segurança");
    textField(security,"Porta HTTP / SSE",s.mcpPort,async v=>{await saveSetting({mcpPort:Number(v)});await settingsSection(section);});
    checkField(security,"Permitir conexões de outras máquinas / túneis de rede (0.0.0.0)","mcpRemote",
      "Conexões da rede exigem autenticação.",true);
    checkField(security,"Exigir autenticação via Bearer Token","mcpRequireAuth","",true);
    if(s.mcpRequireAuth||s.mcpRemote){
      const value=el("code","••••••••••••••••••••••••");
      security.append(value);
      buttonRow(security,action("Mostrar token",()=>{value.textContent=connection.token;}),action("Copiar token",()=>copyText(connection.token)));
    }
    const help=card(box,"Como conectar seu assistente de IA");
    const json=el("pre");json.textContent=JSON.stringify(connection.stdio,null,2);
    selectField(help,"Guia",[["stdio","Local (stdio)"],["sse","HTTP / SSE"],["rest","REST / OpenAPI"]],"stdio",
      value=>{json.textContent=value==="stdio"?JSON.stringify(connection.stdio,null,2):connection.localURL+(value==="sse"?"/sse":"/openapi.json");});
    help.append(json);buttonRow(help,action("Copiar configuração",()=>copyText(json.textContent),"","copy"));
  }else{
    const updates=card(box,"Versão instalada");
    updates.append(el("p","anotAI v"+state.data.version));
    if(isMac){updates.append(el("p","Para atualizar, substitua o aplicativo na pasta Aplicativos pela nova versão."));return;}
    buttonRow(updates,action("Verificar atualizações",async()=>{
      state.update=await api("checkUpdate");
      renderUpdateBanner();await settingsSection(section);
      if(!state.update)toast("Você está na versão mais recente disponível.");
    },"","refresh"));
    if(state.update){
      const release=card(box,"Nova versão: "+state.update);
      buttonRow(release,action("Ver notas da versão",()=>api("releaseNotes",{tag:state.update})),
        action("Atualizar e reiniciar",installUpdate,"primary","update"));
    }
  }
}

async function chooseModel(source,key){
  const models=await api("listModels",{source});
  if(!models.length){toast("Nenhum modelo disponível.");return;}
  menu("Escolher modelo",models.map(model=>[model,async()=>{
    await saveSetting({[key]:model});await settingsSection(state.section);
  }]));
}
