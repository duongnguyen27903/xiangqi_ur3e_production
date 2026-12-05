"""Static inventory, no project imports or hardware access. Usage: python build_inventory.py source.zip output_dir"""
import ast, csv, hashlib, json, re, sys, zipfile
from pathlib import Path, PurePosixPath
from collections import Counter

def save(out,name,headers,rows):
    with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f); w.writerow(headers); w.writerows(rows)

def scan(source,out):
    out.mkdir(parents=True,exist_ok=True)
    z=zipfile.ZipFile(source); entries={i.filename.split('/',1)[1]:i for i in z.infolist() if not i.is_dir() and '/' in i.filename}
    paths=sorted(p for p in entries if '__pycache__' not in p.split('/') and not p.endswith('.pyc'))
    oldmap={}
    if (out/'file_ids.json').exists(): oldmap=json.loads((out/'file_ids.json').read_text())
    ids=dict(oldmap); seq=max([int(v[2:]) for v in ids.values()] or [0])
    for p in paths:
        if p not in ids: seq+=1; ids[p]=f'F-{seq:03d}'
    (out/'file_ids.json').write_text(json.dumps(ids,indent=2),encoding='utf-8')
    mods={p[:-3].replace('/','.') .removesuffix('.__init__'):p for p in paths if p.endswith('.py')}
    roots={s.split('.')[0] for s in mods}; imports=[]; symbols=[]; calls=[]; callbacks=[]; errors=[]; rows=[]; deps=Counter(); trees={}
    for p in paths:
        raw=z.read(entries[p]); h=hashlib.sha256(raw).hexdigest(); loc=''
        if p.endswith(('.py','.js','.bat','.css','.html','.md','.yaml','.txt','.json')):
            loc=len(raw.splitlines())
        rows.append([ids[p],p,entries[p].file_size,loc,h])
        if p.endswith('.py'):
            try: trees[p]=ast.parse(raw,filename=p)
            except (SyntaxError,ValueError) as e: errors.append([p,str(e)])
    def resolve(name):
        return mods.get(name)
    class Walk(ast.NodeVisitor):
        def __init__(self,p): self.p=p; self.stack=[]
        def scope(self): return '.'.join(self.stack) or '<module>'
        def definition(self,n,kind):
            q='.'.join(self.stack+[n.name]); symbols.append([ids[self.p],self.p,q,kind,n.lineno,n.end_lineno]); self.stack.append(n.name); self.generic_visit(n); self.stack.pop()
        def visit_ClassDef(self,n): self.definition(n,'class')
        def visit_FunctionDef(self,n): self.definition(n,'function')
        def visit_AsyncFunctionDef(self,n): self.definition(n,'async function')
        def edge(self,n,target,statement):
            if target in mods: kind='local'; dest=mods[target]; deps[(self.p,dest)]+=1
            else: kind='unresolved local' if target.split('.')[0] in roots else 'external/stdlib'; dest=''
            imports.append([ids[self.p],self.p,self.scope(),n.lineno,statement,target,kind,ids.get(dest,''),dest])
        def visit_Import(self,n):
            for a in n.names:self.edge(n,a.name,ast.unparse(n))
        def visit_ImportFrom(self,n):
            base=n.module or ''
            if n.level:
                pkg=self.p[:-3].replace('/','.').split('.')[:-1]; base='.'.join(pkg[:len(pkg)-n.level+1]+([base] if base else []))
            for a in n.names:
                full=base+'.'+a.name if base else a.name; self.edge(n,full if full in mods else base,ast.unparse(n))
        def visit_Call(self,n):
            callee=ast.unparse(n.func); calls.append([ids[self.p],self.p,self.scope(),n.lineno,callee])
            if isinstance(n.func,ast.Attribute) and n.func.attr in {'click','change','submit','stream','load','then','tick','select','release','input'}:
                if self.p=='app.py':
                    fn=next((ast.unparse(k.value) for k in n.keywords if k.arg=='fn'),ast.unparse(n.args[0]) if n.args else '')
                    if fn: callbacks.append([self.p,n.lineno,callee,fn])
            self.generic_visit(n)
    for p,t in trees.items(): Walk(p).visit(t)
    js_edges=[]
    for p in paths:
        if not p.endswith('.js'): continue
        for i,line in enumerate(z.read(entries[p]).decode('utf-8',errors='replace').splitlines(),1):
            for m in re.finditer(r'''(?:require\s*\(\s*|from\s+|import\s+)['"]([^'"]+)['"]''',line): js_edges.append([p,i,m.group(1)])
    save(out,'files.csv',['ID','Path','Bytes','Lines','SHA256'],rows)
    save(out,'imports.csv',['Source ID','Source','Scope','Line','Statement','Target module','Kind','Target ID','Target path'],imports)
    save(out,'local_edges.csv',['Source ID','Source','Target ID','Target','Import occurrences'],[[ids[a],a,ids[b],b,c] for (a,b),c in sorted(deps.items())])
    save(out,'symbols.csv',['File ID','Path','Symbol','Kind','Start','End'],symbols)
    save(out,'calls.csv',['File ID','Path','Scope','Line','Callee expression (unresolved)'],calls)
    save(out,'ui_callbacks_candidates.csv',['Path','Line','Binding','Callback candidate'],callbacks)
    save(out,'js_import_candidates.csv',['Path','Line','Specifier'],js_edges)
    save(out,'parse_errors.csv',['Path','Error'],errors)
    meta={'source':Path(source).name,'sha256':hashlib.file_digest(open(source,'rb'),'sha256').hexdigest(),'files':len(paths),'generated_cache_excluded':len(entries)-len(paths),'python_files':len(trees),'symbols':len(symbols),'call_expressions':len(calls),'local_import_edges':len(deps),'imports':len(imports),'ui_callback_candidates':len(callbacks),'js_import_candidates':len(js_edges),'parse_errors':len(errors)}
    (out/'baseline.json').write_text(json.dumps(meta,indent=2),encoding='utf-8'); print(meta)
if __name__=='__main__': scan(sys.argv[1],Path(sys.argv[2]))
