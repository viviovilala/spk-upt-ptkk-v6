"""Vercel Flask entry point. Fail closed, including private downloads."""
import os, hmac, logging
from flask import Flask, request, Response
from runtime import authorized, csrf_token, database_request, json_response, SECURITY, ROOT, configuration, database_error_code
from web_assets import ASSETS
import base64, zlib
app=Flask(__name__,static_folder=None)
app.config['MAX_CONTENT_LENGTH']=4_000_000

def respond(t):
    data,status,headers=t
    return Response(data,status=status,headers=headers)

@app.errorhandler(413)
def too_large(_):return respond(json_response({'error':'Ukuran permintaan melebihi 4 MB.'},413))

@app.route('/',defaults={'path':''},methods=['GET','POST'])
@app.route('/<path:path>',methods=['GET','POST'])
def route(path):
    user,password,url,errors=configuration(os.environ)
    if errors:
        logging.error('SPK cloud configuration invalid: %s', ','.join(errors))
        return respond(json_response({'error':'Konfigurasi layanan perlu diperbaiki oleh administrator.', 'code': 'SPK_CONFIG', 'issues':errors, 'cloud_patch':'6.0'},503))
    if not authorized(request.headers.get('Authorization',''),user,password):
        body,status,heads=json_response({'error':'Masukkan kredensial akses SPK.'},401)
        return respond((body,status,{**heads,'WWW-Authenticate':'Basic realm="UPT PTKK SPK", charset="UTF-8"'}))
    if request.method=='GET' and path in ('','app.js','style.css','favicon.ico'):
        if path=='favicon.ico':return Response(status=204,headers=SECURITY)
        name=path or 'index.html'; mime={'index.html':'text/html; charset=utf-8','app.js':'application/javascript; charset=utf-8','style.css':'text/css; charset=utf-8'}[name]
        return Response(zlib.decompress(base64.b64decode(ASSETS[name])),headers={**SECURITY,'Content-Type':mime})
    if not path.startswith('api/'):
        return respond(json_response({'error':'Tidak ditemukan'},404))
    token=csrf_token(user,password)
    if request.method=='POST':
        if request.mimetype!='application/json' or not hmac.compare_digest(request.headers.get('X-SPK-Token',''),token):
            return respond(json_response({'error':'Token atau format permintaan tidak sah. Muat ulang halaman.'},403))
        if request.headers.get('Sec-Fetch-Site')=='cross-site':
            return respond(json_response({'error':'Permintaan lintas situs ditolak.'},403))
    try:
        q=request.query_string.decode('ascii'); full='/'+path+('?' + q if q else '')
        body=request.get_data(); headers=dict(request.headers);headers['Content-Length']=str(len(body))
        # HTTP header spelling must match the original local handler.
        headers['X-SPK-Token']=request.headers.get('X-SPK-Token','')
        return respond(database_request(request.method,full,headers,body,token,url))
    except Exception as e:
        code=database_error_code(e)
        logging.error('SPK request failed: %s (%s)',code,type(e).__name__) # Never log credentials or participant payloads.
        return respond(json_response({'error':'Penyimpanan atau perhitungan tidak tersedia. Hubungi administrator.','code':code},503))
