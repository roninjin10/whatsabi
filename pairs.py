import hashlib,json,pathlib,os,re,subprocess as sp,sys,time,shutil
P=pathlib.Path
r=P.cwd()
out=r/'results'
out.mkdir(exist_ok=True)
batch=int(sys.argv[1])
def run(*argv,**kwargs):return sp.check_output(argv,text=True,stderr=sp.STDOUT,**kwargs)
def git(*args):return run('git',*args).strip()
sp.run(['git','clone','--depth=110','--no-tags','-b','upstream-efcccc01','https://github.com/roninjin10/whatsabi','source'],check=True)
for v in ['10.34.5','11.22.0']:
 sp.run(['npm','install','--prefix',str(r/v),'--no-audit','--no-fund','pnpm@'+v],check=True)
# Install the identical pinned CLI on the agent's PATH once, outside the checkout.
sp.run(['npm','install','--prefix',str(r/'agent'),'--no-audit','--no-fund','--ignore-scripts',
        'https://codeload.github.com/smithersai/smithers/tar.gz/65d06c178a6aaba1f9120eb1a06b925fbc04b9cc'],check=True)
os.environ['PATH']=str(r/'agent/node_modules/.bin')+':'+os.environ['PATH']
os.chdir('source')
assert git('rev-parse','HEAD')=='efcccc011a9cb0bca3cdf3ad7e8255bd337125ba'
rows=re.findall(r'(?m)^([a-f0-9]{40}) Merge pull request #(\d+)',git('log','--first-parent','--format=%H %s'))[:13]
assert len(rows)==13
search=os.environ['PATH']
os.environ.update(CI='true',SKIP_CACHED='1')
os.environ.pop('ONLINE',None)
def digest():
 files={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for ext in ['esm','cjs','types'] for f in sorted(P('lib.'+ext).rglob('*')) if f.is_file()}
 return len(files),hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
def clean():
 for ext in ['esm','cjs','types']:shutil.rmtree('lib.'+ext,ignore_errors=True)
def stock():
 clean()
 t=time.monotonic()
 procs=[sp.Popen(['node_modules/.bin/tsc','-p','tsconfig.'+ext+'.json']) for ext in ('esm','cjs','types')]
 procs.append(sp.Popen(['node_modules/.bin/vitest','run','--threads=false','--testNamePattern=^(?!.*(?:detecting zero selector|loaders: ABILoader suite))','--reporter=json','--outputFile='+str(r/'ref.json')]))
 codes=[p.wait() for p in procs]
 assert codes==[0]*4,codes
 for ext in ('esm','cjs'):shutil.copyfile('package.'+ext+'.json','lib.'+ext+'/package.json')
 wall=time.monotonic()-t
 inv=run('node','-e',"""let x=require('../ref.json').testResults.flatMap(f=>f.assertionResults.map(t=>[require('path').relative('.',f.name),t.fullName.replace(/^ /,''),t.status==='passed'?'pass':t.status==='skipped'?'skip':t.status]));console.log(require('crypto').createHash('sha256').update(JSON.stringify(x.sort())).digest('hex'))""").strip()
 return wall,inv,digest()
def setup():print(run(*'pnpm --package=https://codeload.github.com/smithersai/smithers/tar.gz/65d06c178a6aaba1f9120eb1a06b925fbc04b9cc dlx smithers init --write --pin=65d06c178a6aaba1f9120eb1a06b925fbc04b9cc'.split())[-320:])
def fast():
 started=time.monotonic()
 stdout=run('smithers','affected',timeout=170)
 wall=time.monotonic()-started
 row=next(json.loads(s) for s in stdout.splitlines() if s.startswith('{"inventoryHash"'))
 return wall,row,digest()
errors=0
for idx,(sha,pr) in enumerate(rows):
 if idx%4!=batch:continue
 print('PR',pr,sha)
 try:
  parent=git('rev-parse',sha+'^')
  for ref in [sha,parent]:
   assert 'elizaos' not in git('show',ref+':pnpm-lock.yaml').lower()
  warm=not git('diff','--name-only',parent,sha,'--','pnpm-lock.yaml','package.json','pnpm-workspace.yaml','tsconfig*.json')
  git('restore','--source=HEAD','package.json')
  git('switch','-q','--detach',sha)
  v='11.22.0' if P('pnpm-workspace.yaml').exists() else '10.34.5'
  os.environ['PATH']=str(r/v/'node_modules/.bin')+':'+search
  shutil.rmtree('node_modules',ignore_errors=True)
  print(run('pnpm','install','--frozen-lockfile','--ignore-scripts','--reporter=append-only')[-170:])
  if idx%2==0:b,inv,expected=stock()
  clean()
  if warm:
   git('switch','-q','--detach',parent)
   setup()
   fast()
   git('switch','-q','--detach',sha)
  else:setup()
  a,res,actual=fast()
  if idx%2:b,inv,expected=stock()
  row=dict(pr=int(pr),head=sha,parent=parent,full=b,affected=a,warm=warm,files=actual[0],outputs=actual[1],expected=expected[1],inventory=inv,**res)
  print(json.dumps(row))
  with (out/'timings.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
  assert expected==actual and res['inventoryHash']==inv and actual[0]>0
 except Exception as e:
  errors+=1
  print('FAILED',pr,str(e)[:500],(getattr(e,'output','') or '')[-1000:])
sys.exit(int(errors>0))
