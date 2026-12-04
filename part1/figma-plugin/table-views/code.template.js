const DB = __DATA__;
const SPECS = [
 ['study_group','S3 · Учебные группы','Учебные группы',['Номер группы','Год поступления'],[400,360],'номер группы','Год поступления'],
 ['teacher','S4 · Преподаватели','Преподаватели',['ID','Фамилия','Имя','Отчество','Должность'],[70,150,140,165,280],'фамилия, имя','Должность'],
 ['discipline','S5 · Дисциплины','Дисциплины',['ID','Название дисциплины'],[90,650],'название дисциплины','Название'],
 ['discipline_course','S6 · Курсы дисциплин','Курсы дисциплин',['ID курса','Семестр','Учебный год','ID дисциплины','ID преподавателя','Группа'],[100,115,155,165,180,165],'курс, группа','Семестр'],
 ['discipline_teacher','S7 · Дисциплины и преподаватели','Дисциплины и преподаватели',['ID дисциплины','ID преподавателя'],[360,360],'ID дисциплины, преподавателя','Дисциплина'],
 ['lesson','S8 · Занятия','Занятия',['ID','Дата','Тема','Тип занятия','Аудитория','ID курса'],[60,115,280,210,120,105],'тема, аудитория','Тип занятия'],
 ['control_result','S9 · Результаты контроля','Результаты контроля',['ID','Оценка','Вид контроля','Дата контроля','ID студента','ID занятия'],[60,140,260,150,145,145],'студент, вид контроля','Вид контроля']
];
const rgb = h => ({r:parseInt(h.slice(0,2),16)/255,g:parseInt(h.slice(2,4),16)/255,b:parseInt(h.slice(4,6),16)/255});
const paint = h => [{type:'SOLID',color:rgb(h)}];
function noFill(n){n.fills=[];}
function rect(parent,x,y,w,h,fill,stroke,r=0){let n=figma.createRectangle();parent.appendChild(n);n.x=x;n.y=y;n.resize(w,h);n.fills=paint(fill);if(stroke){n.strokes=paint(stroke);n.strokeWeight=1;}n.cornerRadius=r;return n;}
let reg,bold;
function text(parent,s,x,y,size,color,weight,w){let n=figma.createText();parent.appendChild(n);n.fontName=weight==='bold'?bold:reg;n.fontSize=size;n.fills=paint(color);n.characters=String(s);n.x=x;n.y=y;if(w){n.textAutoResize='HEIGHT';n.resize(w,Math.max(1,n.height));}return n;}
function frame(parent,name,x,y,w,h,fill,stroke,r=0){let n=figma.createFrame();parent.appendChild(n);n.name=name;n.layoutMode='NONE';n.resize(w,h);n.x=x;n.y=y;n.clipsContent=false;n.fills=fill?paint(fill):[];if(stroke){n.strokes=paint(stroke);n.strokeWeight=1;}n.cornerRadius=r;return n;}
async function changeText(n,s){if(!n||n.type!=='TEXT')return;let fs=n.getRangeAllFontNames(0,n.characters.length);for(const f of fs)await figma.loadFontAsync(f);if(n.characters.length===0 && n.fontName!==figma.mixed)await figma.loadFontAsync(n.fontName);n.characters=s;}
function find(n,name){return n.findOne(x=>x.name===name);}
function button(parent,label,x,y,w,h,primary){let b=frame(parent,'Кнопка · '+label,x,y,w,h,primary?'2563EB':'FFFFFF',primary?null:'CBD5E1',6);text(b,label,11,8,13,primary?'FFFFFF':'334155','regular',w-20);return b;}
function cloneButton(src,parent,x,y){const n=src.clone();parent.appendChild(n);n.x=x;n.y=y;return n;}
async function make(spec,src,buttons){const [key,name,title,labels,widths,search,filter]=spec;let root=src.clone();figma.currentPage.appendChild(root);root.visible=false;try {root.name=name;root.setPluginData('lab3-table',key);root.resize(1440,800);
 let main=find(root,'Main');if(!main)throw Error('Не найдена Main в шаблоне');let top=find(main,'Topbar');let content=find(main,'Content');if(!top||!content)throw Error('Не найдены Topbar/Content');
 let bread=find(top,'Breadcrumb');await changeText(bread,'Таблицы / '+key);
 let searchNode=find(top,'Search');if(searchNode){let texts=searchNode.findAll(x=>x.type==='TEXT');let placeholder=texts.find(x=>/фамили|имя|почта|поиск/i.test(x.characters))||texts[texts.length-1];let short={study_group:'Номер группы',teacher:'Фамилия',discipline:'Название',discipline_course:'Группа или ID',discipline_teacher:'ID дисциплины',lesson:'Тема занятия',control_result:'Студент или вид'};if(placeholder)await changeText(placeholder,'Поиск: '+short[key]);}
 let idx=main.children.indexOf(content);let cw=content.width,ch=content.height;content.remove();let body=figma.createFrame();main.insertChild(idx,body);body.name='Содержимое · '+key;body.layoutMode='NONE';body.resize(cw,ch);body.fills=paint('F8FAFC');body.clipsContent=true;try{body.layoutSizingHorizontal='FILL';body.layoutSizingVertical='FILL';}catch(e){}
 const W=cw; text(body,title,24,24,24,'0F172A','bold');text(body,`Таблица ${key} · ${DB[key].rows.length} записей`,24,61,12,'64748B');
 let exp=buttons.export?cloneButton(buttons.export,body,W-290,28):button(body,'Экспорт',W-290,28,110,36,false);let add=buttons.add?cloneButton(buttons.add,body,W-168,28):button(body,'Добавить запись',W-168,28,144,36,true);
 text(body,'Таблица',24,117,12,'334155','bold');rect(body,24,137,190,36,'FFFFFF','CBD5E1',6);text(body,key,36,146,13,'475569');text(body,'⌄',188,146,13,'64748B');
 text(body,filter,230,117,12,'334155','bold');rect(body,230,137,190,36,'FFFFFF','CBD5E1',6);text(body,'Все значения',242,146,13,'475569');text(body,'⌄',394,146,13,'64748B');text(body,'Сортировка: '+labels[0]+' ↑',W-270,151,12,'64748B');
 let tx=24,ty=198,tw=W-48;let rows=DB[key].rows;let th=42,rh=48,footer=56;let table=frame(body,'Таблица · '+key,tx,ty,tw,th+rh*rows.length+footer,'FFFFFF','E2E8F0',8);table.clipsContent=true;
 rect(table,0,0,tw,th,'F1F5F9',null);let avail=tw-150;let sum=widths.reduce((a,b)=>a+b,0);let ws=widths.map(v=>v/sum*avail);let x=12;labels.forEach((v,i)=>{text(table,v+' ↕',x,7,12,'475569','bold',ws[i]-8);text(table,DB[key].columns[i],x,24,9,'64748B',null,ws[i]-8);x+=ws[i]});
 rows.forEach((row,ri)=>{let y=th+ri*rh;if(ri%2===1)rect(table,0,y,tw,rh,'F8FAFC',null);rect(table,0,y,tw,1,'E2E8F0',null);let x=12;row.forEach((v,i)=>{text(table,v===null?'—':String(v),x,y+14,12,'0F172A',null,ws[i]-9);x+=ws[i]});
 let actions=frame(table,'Действия · '+(ri+1),tw-144,y+7,138,34,null,null);button(actions,'Изм.',0,0,62,32,false);button(actions,'Удал.',67,0,65,32,false);
 });
 text(table,`Показано 1–${rows.length} из ${rows.length}`,16,th+rh*rows.length+20,12,'64748B');rect(table,tw-45,th+rh*rows.length+12,30,30,'2563EB',null,5);text(table,'1',tw-34,th+rh*rows.length+19,12,'FFFFFF');
 return root;} catch(e) {root.remove(); throw e;}
}
async function run(){let made=[];try{await figma.currentPage.loadAsync();const source=await figma.getNodeByIdAsync('9:287');if(!source||source.type!=='FRAME'||source.parent!==figma.currentPage)throw Error('Исходный S2 не найден на текущей странице');let draft=await figma.getNodeByIdAsync('44:562');let s3=(draft&&draft.type==='FRAME'&&draft.parent===figma.currentPage)?draft:source;
 let content=find(source,'Content');if(!content)throw Error('Шаблон не содержит Content');let buttons={export:find(content,'btn/export'),add:find(content,'btn/add')};
 let sample=source.findOne(n=>n.type==='TEXT'&&n.fontName!==figma.mixed);reg=sample?sample.fontName:{family:'Inter',style:'Regular'};await figma.loadFontAsync(reg);bold=reg;try{const candidate={family:reg.family,style:'Bold'};await figma.loadFontAsync(candidate);bold=candidate;}catch(e){}
 for(let i=0;i<SPECS.length;i++){let n=await make(SPECS[i],i===0?s3:source,buttons);made.push(n);n.x=source.x+i*1520;n.y=source.y+1000;}
 // Commit only after every view has been constructed successfully.
 const obsolete=figma.currentPage.children.filter(n=>!made.includes(n)&&n.getPluginData('lab3-table')&&SPECS.some(s=>s[0]===n.getPluginData('lab3-table')));for(const n of obsolete)n.remove();if(draft&&draft.parent===figma.currentPage&&draft!==source)draft.remove();for(const n of made)n.visible=true;
 figma.currentPage.selection=made;figma.viewport.scrollAndZoomIntoView(made);figma.notify('Созданы 7 экранов таблиц.');figma.closePlugin('Созданы 7 экранов таблиц.');
 }catch(e){for(const n of made){try{n.remove()}catch(_){}}figma.closePlugin('Ошибка: '+String(e&&e.message||e));}}
run();
