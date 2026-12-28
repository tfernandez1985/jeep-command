#!/usr/bin/env python3
"""Local Jeep Command server and Linux FTDI reader. Python 3 stdlib only."""
import argparse, fcntl, glob, ipaddress, json, os, re, select, ssl, struct, termios, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
FILES = {'/': 'index.html', '/index.html':'index.html', '/sw.js':'sw.js',
         '/manifest.webmanifest':'manifest.webmanifest','/icon-192.png':'icon-192.png','/icon-512.png':'icon-512.png'}
MIME = {'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8',
        '.png':'image/png','.webmanifest':'application/manifest+json'}
FIELDS = [
    ('010C',0x0c,2,'rpm',lambda v:(v[0]*256+v[1])/4),
    ('010D',0x0d,1,'speed_mph',lambda v:v[0]*.621371),
    ('0105',0x05,1,'coolant_f',lambda v:(v[0]-40)*1.8+32),
    ('012F',0x2f,1,'fuel_pct',lambda v:v[0]*100/255),
    ('0104',0x04,1,'load_pct',lambda v:v[0]*100/255),
    ('0111',0x11,1,'throttle_pct',lambda v:v[0]*100/255),
    ('010F',0x0f,1,'intake_f',lambda v:(v[0]-40)*1.8+32),
]
def parse_pid(reply,pid,n):
    prefix=f'41{pid:02X}'
    matches=[]
    for line in re.split(r'[\r\n>]',reply.upper()):
        clean=''.join(line.split())
        if not re.fullmatch(r'[0-9A-F]+',clean):
            continue
        header=''
        if re.match(r'^7E[89A-F][0-8][0-9A-F]',clean):
            header,clean=clean[:3],clean[5:]
        if clean.startswith(prefix) and len(clean)>=4+n*2:
            matches.append((header,bytes.fromhex(clean[4:4+n*2])))
    return next((value for header,value in matches if header=='7E8'),matches[0][1] if matches else None)

class Elm:
    def __init__(self,path,baud):
        self.fd=os.open(path,os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK)
        try:
            # Avoid two processes talking to the same adapter.
            fcntl.ioctl(self.fd,termios.TIOCEXCL)
            settings=termios.tcgetattr(self.fd)
            speed=getattr(termios,'B'+str(baud))
            settings[0]=settings[1]=settings[3]=0
            settings[2]=termios.CS8|termios.CREAD|termios.CLOCAL
            settings[4]=settings[5]=speed
            settings[6][termios.VMIN]=0
            settings[6][termios.VTIME]=0
            termios.tcsetattr(self.fd,termios.TCSANOW,settings)
            try:
                fcntl.ioctl(self.fd,termios.TIOCMBIS,struct.pack('i',termios.TIOCM_DTR|termios.TIOCM_RTS))
            except OSError: pass
            time.sleep(.15)
            termios.tcflush(self.fd,termios.TCIOFLUSH)
        except BaseException:
            self.close()
            raise
    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd=None
    def command(self,cmd,seconds):
        # No incoming commands from web clients: fixed read-only commands only.
        data=(cmd+'\r').encode('ascii')
        until=time.monotonic()+seconds
        while data:
            left=until-time.monotonic()
            if left<=0 or not select.select([],[self.fd],[],left)[1]:
                raise TimeoutError(f'{cmd}: write timed out')
            data=data[os.write(self.fd,data):]
        response=b''
        while b'>' not in response:
            left=until-time.monotonic()
            if left<=0 or not select.select([self.fd],[],[],left)[0]:
                raise TimeoutError(f'{cmd}: no ELM327 prompt')
            part=os.read(self.fd,4096)
            if not part: raise OSError('Serial adapter removed')
            response+=part
            if len(response)>8192: raise ValueError('Unexpected serial reply')
        return response.split(b'>',1)[0].decode('ascii','replace')

class Reader:
    def __init__(self,port,baud):
        self.port,self.baud=port,baud
        self.lock=threading.Lock()
        self.status='Waiting for USB adapter'
        self.data,self.updated={},None
    def update(self,status,data=None):
        with self.lock:
            self.status=status
            self.data=data or {}
            self.updated=time.monotonic() if data else None
    def snapshot(self):
        with self.lock:
            age=int((time.monotonic()-self.updated)*1000) if self.updated is not None else None
            return {'status': self.status if age is None or age<6500 else 'Waiting for fresh ECU readings',
                    'live': age is not None and age<6500, 'age_ms':age,
                    'data':self.data if age is not None and age<6500 else {}}
    def device(self):
        if self.port!='auto': return self.port
        # Only auto-select FTDI USB UARTs; specify --serial for other ports.
        candidates=sorted(glob.glob('/dev/serial/by-id/*FTDI*')+glob.glob('/dev/serial/by-id/*FT232*'))
        candidates=list(dict.fromkeys(os.path.realpath(p) for p in candidates))
        if len(candidates)==1:return candidates[0]
        # Some clones omit the FTDI vendor name from the by-id symlink.
        if not candidates:
            for entry in Path('/sys/class/tty').glob('ttyUSB*'):
                for parent in (entry/'device').resolve().parents:
                    try:
                        if (parent/'idVendor').read_text().strip()=='0403' and (parent/'idProduct').read_text().strip()=='6001':
                            candidates.append('/dev/'+entry.name);break
                    except OSError: continue
        if len(candidates)==1:return candidates[0]
        raise FileNotFoundError('Plug in one FTDI adapter or set --serial /dev/ttyUSB0')
    def run(self):
        while True:
            elm=None
            try:
                path=self.device()
                self.update(f'Opening {path} at {self.baud} baud')
                elm=Elm(path,self.baud)
                identity=elm.command('ATZ',8)
                if not re.search(r'ELM|STN|OBD',identity,re.I):raise ValueError('ATZ did not identify an ELM327')
                print('ATZ:',identity.strip().replace('\r',' '),flush=True)
                for cmd in ('ATE0','ATL0','ATSP6','ATS1','ATH1'):
                    reply=elm.command(cmd,4)
                    print(cmd,reply.strip(),flush=True)
                    if not re.search(r'\bOK\b',reply,re.I):raise ValueError(f'{cmd}: initialization rejected')
                print('0100:',elm.command('0100',10).strip(),flush=True)
                while True:
                    values={}
                    for cmd,pid,n,key,decode in FIELDS:
                        v=parse_pid(elm.command(cmd,3.5),pid,n)
                        if v is not None:values[key]=decode(v)
                    m=re.search(r'(\d{1,2}(?:\.\d+)?)\s*V\b',elm.command('ATRV',3.5),re.I)
                    if m and 5<float(m[1])<20: values['battery_v']=float(m[1])
                    live='rpm' in values or 'speed_mph' in values
                    self.update('Live OBD-II · CAN 6' if live else 'Adapter connected; no ECU data — turn ignition on',values)
                    time.sleep(.2 if live else 1)
            except Exception as exc:
                self.update(str(exc)[:200]+' — retrying')
                print('OBD:',exc,flush=True)
            finally:
                if elm:elm.close()
            time.sleep(2)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):return None

def handler(reader,relay_ip,scheme,port):
    opener=build_opener(ProxyHandler({}),NoRedirect())
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,fmt,*args):
            # Avoid printing header values, tokens or periodic polling.
            if self.path not in ('/api/obd','/api/state'):
                super().log_message(fmt,*args)
        def send_bytes(self,code,ctype,data):
            self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer');self.end_headers();self.wfile.write(data)
        def send_json(self,code,obj):
            self.send_bytes(code,'application/json; charset=utf-8',json.dumps(obj,allow_nan=False,ensure_ascii=False).encode())
        def proxy(self,path,method):
            if not relay_ip:return self.send_json(503,{'error':'Relay proxy not configured; start Pi with --relay-ip'})
            origin=self.headers.get('Origin')
            expected=f'{scheme}://{self.headers.get("Host","")}'
            # Reject cross-origin browser access; no CORS headers are exposed.
            if origin and origin!=expected:return self.send_json(403,{'error':'Wrong browser origin'})
            auth=self.headers.get('Authorization','')
            if not re.fullmatch(r'Bearer [A-Za-z0-9._-]{12,80}',auth):return self.send_json(401,{'error':'Controller token required'})
            data=None
            if method=='POST':
                try:
                    if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError()
                    n=int(self.headers.get('Content-Length','0'))
                    if not 1<=n<=200:raise ValueError()
                    obj=json.loads(self.rfile.read(n))
                    if path=='/api/relay':
                        if not isinstance(obj,dict) or set(obj)!={'channel','on'} or type(obj['channel']) is not int or not 0<=obj['channel']<8 or type(obj['on']) is not bool:raise ValueError()
                    elif obj!={}:raise ValueError()
                    data=json.dumps(obj,separators=(',',':')).encode()
                except (ValueError,TypeError):return self.send_json(400,{'error':'Invalid relay command'})
            try:
                req=Request('http://'+relay_ip+path,data=data,method=method,headers={'Authorization':auth,'Content-Type':'application/json'})
                with opener.open(req,timeout=1.2) as resp:
                    obj=json.loads(resp.read(4096))
                if not isinstance(obj,dict) or not isinstance(obj.get('outputs'),list) or len(obj['outputs'])!=8 or any(type(v) is not bool for v in obj['outputs']):raise ValueError('Invalid relay response')
                self.send_json(200,obj)
            except HTTPError as exc:self.send_json(exc.code,{'error':'ESP32 rejected request'})
            except (URLError,OSError,ValueError,TypeError):self.send_json(502,{'error':'ESP32 unavailable or invalid response'})
        def do_GET(self):
            path=urlsplit(self.path).path
            if path=='/api/obd':return self.send_json(200,reader.snapshot())
            if path=='/api/state':return self.proxy(path,'GET')
            if path=='/api/config':return self.send_json(200,{'relay_ip':relay_ip or ''})
            name=FILES.get(path)
            if name:
                p=ROOT/name;return self.send_bytes(200,MIME[p.suffix],p.read_bytes())
            self.send_json(404,{'error':'Not found'})
        def do_POST(self):
            if self.path in ('/api/relay','/api/all-off'):return self.proxy(self.path,'POST')
            self.send_json(405,{'error':'Only fixed auxiliary-relay endpoints are writable'})
    return Handler

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial',default='auto',help='FTDI auto detection or /dev/ttyUSB0')
    parser.add_argument('--baud',type=int,default=500000,choices=[500000,38400,115200,57600,9600])
    parser.add_argument('--relay-ip',default='',help='Existing ESP32 private IPv4 address, optional')
    parser.add_argument('--bind',default='0.0.0.0')
    parser.add_argument('--http',action='store_true',help='Quick test only (port 8080); tablet sensors may be blocked')
    parser.add_argument('--cert',default=str(Path(__file__).parent/'certs/server.crt'))
    parser.add_argument('--key',default=str(Path(__file__).parent/'certs/server.key'))
    args=parser.parse_args()
    if args.relay_ip:
        try:
            address=ipaddress.IPv4Address(args.relay_ip)
            if not any(address in ipaddress.IPv4Network(x) for x in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):raise ValueError()
        except ValueError:parser.error('--relay-ip must be a private IPv4 address')
    scheme,port=('http',8080) if args.http else ('https',8443)
    reader=Reader(args.serial,args.baud)
    server=ThreadingHTTPServer((args.bind,port),handler(reader,args.relay_ip,scheme,port))
    if not args.http:
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version=ssl.TLSVersion.TLSv1_2
        try:context.load_cert_chain(args.cert,args.key)
        except OSError:parser.error('Missing TLS certificate: run pi/make_certificate.sh YOUR_PI_IP first, or use --http for initial test')
        server.socket=context.wrap_socket(server.socket,server_side=True)
    threading.Thread(target=reader.run,daemon=True).start()
    print(f'Jeep Command: {scheme}://YOUR_PI_IP:{port}/ (same private Wi-Fi network)',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
