"""Run with python test_rooms.py in a fresh process."""
import asyncio
import os
import unittest
os.environ["NUMRUSH_DB"] = ":memory:"
from aiohttp.test_utils import TestServer, TestClient
import server

class Rooms(unittest.IsolatedAsyncioTestCase):
    async def test_flow(self):
        server.ROUND = 1
        async with TestClient(TestServer(server.app)) as c:
            origin = str(c.make_url('/')).rstrip('/')
            async def connect(kind, index, code=None):
                w = await c.ws_connect('/ws', origin=origin)
                await w.send_json(dict(type=kind, key=str(index)*32, code=code))
                return w
            async def get(w, kind):
                while True:
                    data = await w.receive_json(timeout=6)
                    if data['type']==kind:
                        return data
            a = await connect('create',1)
            code = (await get(a,'waiting'))['code']
            b = await connect('join',2,code)
            await get(a,'lobby')
            await get(b,'lobby')
            extra = await connect('join',3,code)
            await get(extra,'invalid')
            await extra.close()
            await a.send_json(dict(type='chat',text='Hello'))
            self.assertEqual((await get(b,'chat'))['text'],'Hello')
            for turn in (1,2):
                for w in (a,b):
                    await w.send_json(dict(type='ready'))
                first,second = await asyncio.gather(get(a,'go'), get(b,'go'))
                self.assertEqual(first['prompt'],second['prompt'])
                await a.send_json(dict(type='answer',turn=turn,index=0,value=0))
                await get(a,'next')
                self.assertEqual((await get(b,'end'))['attempts'],[1,0])
            await b.close()
            await get(a,'gone')
            await a.close()
            x = await connect('find',1)
            y = await connect('find',1)
            await get(x,'waiting')
            await get(y,'waiting')
            z = await connect('find',2)
            await get(x,'lobby')
            await get(z,'lobby')
            for w in (x,y,z):
                await w.close()
            data=dict(action='start',key='1'*32)
            res = await (await c.post('/api',json=data)).json()
            self.assertEqual(len(set(res['questions'])),10)
            data.update(action='finish',ticket=res['ticket'],answers=[])
            self.assertEqual((await c.post('/api',json=data)).status,400)
            data.update(answers=[1]*10)
            self.assertEqual((await c.post('/api',json=data)).status,200)
            self.assertEqual((await c.post('/api',json=data)).status,409)

if __name__=='__main__':
    unittest.main()
