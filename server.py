"""Single-process Numrush match service. SQLite rankings."""
import asyncio, json, os, random, secrets, string, time, unicodedata
from collections import deque
from pathlib import Path
from aiohttp import web, WSMsgType
ROOT=Path(__file__).parent
sessions=set()
rooms={}
waiting=[]
ROUND=30
def question(i):
    level=min(i//5,2)
    a=random.randint(1,[10,40,150][level])
    b=random.randint(1,[10,36,99][level])
    op=random.randrange(4)
    if op==1 and a<b:a,b=b,a
    if op>=2:
        a=random.randint(2,[5,12,25][level])
        b=random.randint(2,[9,12,15][level])
        if op==3:a*=b
    return f"{a} {'+−×÷'[op]} {b}",(a+b,a-b,a*b,a//b)[op]
import sqlite3,hashlib,re
db=sqlite3.connect(os.getenv("NUMRUSH_DB",str(ROOT/"scores.db")))
db.execute("create table if not exists players(id text primary key,level integer default 0,wins integer default 0,best integer default 0)")
def identity(key):
    if isinstance(key,str) and re.fullmatch("[a-f0-9]{32}",key):
        return hashlib.sha256(key.encode()).hexdigest()
def alias(uid):return "Runner "+uid[:7].upper()
def record(uid,score,win):
    if not uid:return
    with db:
        db.execute("insert into players(id,wins,best) values(?,?,?) on conflict(id) do update set wins=wins+excluded.wins,best=max(best,excluded.best)",(uid,int(win),score))
pending={}
async def api(req):
    if req.content_type!="application/json":raise web.HTTPBadRequest()
    try:m=await req.json()
    except ValueError:raise web.HTTPBadRequest()
    if not isinstance(m,dict):raise web.HTTPBadRequest()
    uid=identity(m.get('key'))
    if not uid:raise web.HTTPBadRequest()
    level=(db.execute("select level from players where id=?",(uid,)).fetchone() or (0,))[0]
    out=dict(name=alias(uid),level=level)
    if m.get("action")=="board":
        for key in ("wins","level"):
            out[key+"List"]=[(alias(i),l,w,b) for i,l,w,b in db.execute(f"select id,level,wins,best from players where {key}>0 order by {key} desc,best desc,id limit 20")]
    elif m.get("action")=="start":
        if len(pending)>=2000:pending.pop(next(iter(pending)))
        q=[]
        while len(q)<10:
            j=len(q)
            n=level+1
            a=random.randint(2+n,6+3*n)
            b=random.randint(1,4+n)
            op=j%min(n,4)
            if op==1 and a<b:a,b=b,a
            if op==3:a*=b
            t=f"{a} {'+−×÷'[op]} {b}"
            v=(a+b,a-b,a*b,a//b)[op]
            if n>=5:
                c=random.randint(1,2*n)
                t=f"({t}) + {c}"
                v+=c
            if all(prev!=t for prev,_ in q):q.append((t,v))
        out['ticket']=secrets.token_hex(12)
        out['questions']=[t for t,v in q]
        pending[out['ticket']]=(uid,level,q)
    elif m.get("action")=="finish":
        entry=pending.get(str(m.get("ticket")))
        if not entry or entry[:2]!=(uid,level):raise web.HTTPConflict()
        if not isinstance(m.get("answers"),list) or len(m["answers"])!=10 or any(type(a)!=int for a in m["answers"]):
            raise web.HTTPBadRequest()
        pending.pop(m["ticket"])
        answers=[v for t,v in entry[2]]
        score=sum(type(a)==int and a==v for a,v in zip(m['answers'],answers))
        out.update(answers=answers,score=score)
        if score>=8:
            with db:db.execute("insert into players(id,level) values(?,1) on conflict(id) do update set level=level+1",(uid,))
            out['level']+=1
    return web.json_response(out)
class Room:
    def __init__(self,code=''):
        self.code=code
        self.people=[]
        self.phase='waiting'
        self.task=None
        self.lock=asyncio.Lock()
        self.turn=0
        self.start=0
    async def send(self,**data):
        for person in self.people[:]:
            if not person.closed:
                try: await person.send_json(data)
                except ConnectionError:pass
    async def join(self,ws):
        self.people.append(ws)
        if len(self.people)==1:
            if not self.code:waiting.append(self)
            await ws.send_json(dict(type='waiting',code=self.code))
        else:
            self.phase='lobby'
            self.ready=[False,False]
            for i,person in enumerate(self.people):
                await person.send_json(dict(type='lobby',side=i))
    async def end(self):
        self.phase='end'
        self.ready=[False,False]
        ids=[p.get('uid') for p in self.people]
        if not self.code and len(set(ids))==2 and all(ids) and min(self.indices)>0:
            for i,uid in enumerate(ids):record(uid,self.scores[i],self.scores[i]>self.scores[1-i])
        await self.send(type='end',scores=self.scores,attempts=self.indices)
    async def timeout(self,t):
        await asyncio.sleep(max(0,t-time.monotonic()))
        async with self.lock:
            if self.phase=='race' and self.start+ROUND==t:await self.end()
    async def message(self,ws,m):
        if len(self.people)!=2 or ws not in self.people:return
        i=self.people.index(ws)
        kind=m.get('type')
        if kind=='chat':
            msg=m.get('text')
            if not isinstance(msg,str):return
            msg=' '.join(''.join(c for c in msg if not unicodedata.category(c).startswith('C')).split())[:140]
            if msg:await self.send(type='chat',side=i,text=msg)
        if kind=='ready' and self.phase in ('lobby','end'):
            self.ready[i]=True
            await self.send(type='ready',players=self.ready)
            if all(self.ready):
                self.turn+=1
                self.indices=[0,0];self.scores=[0,0]
                self.questions=[question(0)]
                self.last=[0.,0.]
                self.phase='race'
                self.start=time.monotonic()+3
                self.task=asyncio.create_task(self.timeout(self.start+ROUND))
                await self.send(type='race',duration=ROUND,turn=self.turn)
        if kind=='answer' and self.phase=='race' and m.get('turn')==self.turn:
            t=time.monotonic()
            if t>=self.start+ROUND:return await self.end()
            if t<self.start or m.get('index')!=self.indices[i] or type(m.get('value'))!=int:return
            if t-self.last[i]<.12:return await ws.send_json(dict(type='retry'))
            self.last[i]=t
            ix=self.indices[i]
            prompt,ans=self.questions[ix]
            ok=ans==m['value']
            self.scores[i]+=int(ok)
            self.indices[i]+=1
            if len(self.questions)<=ix+1:
                for _ in range(64):
                    candidate=question(ix+1)
                    if candidate not in self.questions:break
                self.questions.append(candidate)
            await ws.send_json(dict(type='next',ok=ok,ans=ans,prompt=self.questions[ix+1][0],index=ix+1))
            await self.send(type='scores',scores=self.scores)
    async def leave(self,ws):
        if self in waiting:waiting.remove(self)
        if self.code and rooms.get(self.code) is self:rooms.pop(self.code,None)
        if self.task:self.task.cancel()
        if ws in self.people:self.people.remove(ws)
        self.phase='closed'
        await self.send(type='gone')
        self.people.clear()
async def reveal(room,turn):
    await asyncio.sleep(max(0,room.start-time.monotonic()))
    async with room.lock:
        if room.phase=='race' and room.turn==turn:
            await room.send(type='go',prompt=room.questions[0][0],left=room.start+ROUND-time.monotonic())
async def socket(req):
    if req.headers.get('Origin') not in ['https://'+req.host,'http://'+req.host]:raise web.HTTPForbidden()
    if len(sessions)>=500:raise web.HTTPServiceUnavailable()
    ws=web.WebSocketResponse(heartbeat=18,max_msg_size=2048,receive_timeout=300)
    await ws.prepare(req)
    sessions.add(ws)
    room=None;traffic=deque();texts=deque()
    try:
        async for event in ws:
            if event.type!=WSMsgType.TEXT:break
            try:m=json.loads(event.data)
            except ValueError:break
            if not isinstance(m,dict):break
            t=time.monotonic()
            while traffic and t-traffic[0]>2:traffic.popleft()
            if len(traffic)>=32:break
            traffic.append(t)
            kind=m.get('type')
            if not room:
                ws["uid"]=identity(m.get("key"))
                if not ws['uid']:break
                if kind=='create':
                    while True:
                        code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
                        if code not in rooms:break
                    room=rooms[code]=Room(code)
                elif kind=='join':
                    key=m.get('code')
                    room=rooms.get(key) if isinstance(key,str) else None
                    if not room or room.phase!='waiting':
                        room=None
                        await ws.send_json(dict(type='invalid'));break
                elif kind=='find':
                    room=next((x for x in waiting if x.people and not x.people[0].closed and x.people[0]['uid']!=ws['uid']),None)
                    if room:waiting.remove(room)
                    else:room=Room()
                else:break
                async with room.lock:
                    if room.phase!='waiting' or len(room.people)>=2 or (room.people and room.people[0].closed):
                        room=None
                        await ws.send_json(dict(type='invalid'));break
                    await room.join(ws)
                continue
            if kind=='chat':
                while texts and t-texts[0]>6:texts.popleft()
                if len(texts)>=5:
                    await ws.send_json(dict(type='slow'));continue
                texts.append(t)
            async with room.lock:
                before=room.turn
                await room.message(ws,m)
                if room.turn!=before:asyncio.create_task(reveal(room,room.turn))
    except (asyncio.TimeoutError,ConnectionError):pass
    finally:
        sessions.discard(ws)
        if room:
            async with room.lock:await room.leave(ws)
        await ws.close()
    return ws
async def index(req):
    return web.FileResponse(ROOT/'index.html',headers={'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY'})
app=web.Application(client_max_size=4096)
app.router.add_post('/api',api)
app.router.add_get('/',index)
app.router.add_get('/ws',socket)
if __name__=='__main__':web.run_app(app,host=os.getenv('HOST','127.0.0.1'),port=int(os.getenv('PORT','8765')))
