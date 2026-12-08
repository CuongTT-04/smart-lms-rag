"""Build a private two-profile notebook from a verified Noob serving export."""
import argparse, base64, copy, hashlib, json, shutil, zipfile
from pathlib import Path
from append_model_profiles import cell_source

SMOKE = r'''
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor
state = _profile_state
report = dict(status='DUAL_MODEL_SMOKE_FAILED', adapter_sha256=EXPECTED_ADAPTER_SHA256,
              scope='Functional smoke on synthetic learning text, not a quality benchmark', cases=[])
source = dict(source_id='S1', chunk_id='serving-smoke-learning',
    document_id='11111111-1111-4111-8111-111111111111',
    version_id='22222222-2222-4222-8222-222222222222',
    document_title='Văn bản kiểm tra dịch vụ', page_number=1,
    text='Học trực tuyến cho phép người học truy cập học liệu qua Internet. '
         'Người học cần lập kế hoạch và chủ động ôn tập. '
         'Giáo viên hướng dẫn, giải đáp thắc mắc và theo dõi tiến độ học tập.')
def call(profile, case, path, payload):
    before = time.monotonic()
    req = Request('http://127.0.0.1:8765'+path, data=json.dumps(payload,ensure_ascii=False).encode(),
        headers={'Authorization':'Bearer '+state['token'],'Content-Type':'application/json',
                 'X-OHAYO-Model-Profile':profile})
    try:
        with urlopen(req,timeout=110) as res:
            body=json.load(res); status=res.status
            ack=res.headers.get('X-OHAYO-Model-Profile'); device=res.headers.get('X-OHAYO-Device')
    except HTTPError as exc:
        status=exc.code; ack=exc.headers.get('X-OHAYO-Model-Profile'); device=None
        try: body=json.loads(exc.read(16384))
        except Exception: body={'code':'UNREADABLE_ERROR'}
    except Exception as exc:
        status=None; ack=None; device=None; body={'error_type':type(exc).__name__}
    output=body.get('output',{})
    passed=status==200 and ack==profile
    if case.startswith('summary'):
        passed=passed and body.get('protocol')=='coherent_summary_v1' and bool(body.get('paragraphs'))
    elif case=='insufficient':
        passed=passed and output.get('status')=='INSUFFICIENT_EVIDENCE' and not output.get('references')
    else:
        passed=passed and output.get('status')=='ANSWERED' and bool(output.get('answer','').strip())
        if case in ('qa','memory','hint'):
            passed=passed and bool(output.get('references')) and all(
                ref.get('source_id')=='S1' for ref in output['references'])
        else:
            passed=passed and output.get('references')==[] and body.get('used_source_ids')==[]
    if case=='memory':
        passed=passed and body.get('memory',{}).get('turns_used',0)>0
    row=dict(profile=profile,case=case,http=status,acknowledged_profile=ack,
             device=device,seconds=round(time.monotonic()-before,3),passed=bool(passed),result=body)
    report['cases'].append(row)
    print(profile,case,'PASS' if passed else 'FAIL','HTTP',status,flush=True)
    return row

for profile in ('base_rag','tuned_rag'):
    qa=dict(question='Học trực tuyến cho phép người học truy cập học liệu bằng cách nào?',
            mode='qa',contexts=[source],exercise=None,config=state['config'],
            history=[],history_protocol='chat_history_v1')
    seed=call(profile,'qa','/generate',qa)
    if seed['passed']:
        call(profile,'memory','/generate',dict(qa,question='Người học cần làm gì để học tốt?',
            history=[dict(question=qa['question'],answer=seed['result']['output']['answer'])]))
    else:
        report['cases'].append(dict(profile=profile,case='memory',passed=False,blocked_by='QA_SEED_FAILED'))
    general_seed=call(profile,'general','/generate',dict(
        question='Kế hoạch ôn tập của tôi tên Hoa Mai. Hãy ghi nhận tên này.',
        mode='general',contexts=[],exercise=None,config=state['config']))
    if general_seed['passed']:
        followup=call(profile,'general_memory','/generate',dict(
            question='Kế hoạch của tôi tên gì?', mode='general',contexts=[],exercise=None,
            config=state['config'],history_protocol='chat_history_v1',history=[
                dict(question='Kế hoạch ôn tập của tôi tên Hoa Mai. Hãy ghi nhận tên này.',
                     answer=general_seed['result']['output']['answer'])]))
        followup['passed']=bool(followup['passed'] and 'hoa mai' in followup['result']['output']['answer'].casefold()
            and followup['result'].get('memory',{}).get('turns_used')==1)
    else:
        report['cases'].append(dict(profile=profile,case='general_memory',passed=False,blocked_by='GENERAL_FAILED'))
    call(profile,'insufficient','/generate',dict(question='Trường này được thành lập vào năm nào?',
        mode='qa',contexts=[source],exercise=None,config=state['config']))
    call(profile,'hint','/generate',dict(question='Em chưa biết bắt đầu, hãy gợi ý một bước thay vì làm hộ.',
        mode='hint',contexts=[source],exercise=dict(assessment_id='serving-smoke',
        title='Lập kế hoạch học trực tuyến',description='Đề xuất cách tự học dựa trên học liệu.',
        kind='TEXT',question=None),config=state['config']))
    mapped=call(profile,'summary_map','/summary',dict(phase='map',config=state['config'],
        records=[dict(id='B1',source_id='S1',text=source['text'])]))
    if mapped['passed']:
        paragraphs=mapped['result']['paragraphs']
        call(profile,'summary_reduce','/summary',dict(phase='reduce',config=state['config'],
            records=[dict(paragraphs=paragraphs),dict(paragraphs=paragraphs)]))
    else:
        report['cases'].append(dict(profile=profile,case='summary_reduce',passed=False,blocked_by='MAP_FAILED'))
with ThreadPoolExecutor(2) as pool:
    futures=[pool.submit(call,profile,'parallel_general','/generate',
        dict(question='Giải thích ngắn gọn lợi ích của việc ôn tập.',mode='general',
             contexts=[],exercise=None,config=state['config'])) for profile in ('base_rag','tuned_rag')]
    for future in futures: future.result()
report['parallel_used_two_gpus']={row.get('device') for row in report['cases']
    if row['case']=='parallel_general'}=={'cuda:0','cuda:1'}
with urlopen(Request('http://127.0.0.1:8765/health',
    headers={'Authorization':'Bearer '+state['token']}),timeout=10) as response:
    report['health']=json.load(response)
report['adapter_state_verified']=all(replica.snapshot()['adapter_state_verified'] for replica in state['replicas'])
if all(row['passed'] for row in report['cases']) and report['parallel_used_two_gpus'] and report['adapter_state_verified']:
    report['status']='DUAL_MODEL_SMOKE_PASSED'
evidence = Path('/kaggle/working') / ('ayo-dual-model-evidence-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
evidence.mkdir()
(evidence/'smoke.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(report['status'])
print('Chạy cell 4 để tải bằng chứng, kể cả khi có ca FAIL. Giữ session để web gọi AI.')
'''
EXPORT = r'''
from IPython.display import FileLink, display
stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
target=Path('/kaggle/working')/('ayo-dual-model-'+stamp+'.zip')
with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(evidence.glob('*.json')):
        archive.write(path,path.name)
receipt=target.with_suffix('.receipt.json')
receipt.write_text(json.dumps(dict(sha256=digest_file(target),size_bytes=target.stat().st_size,
    status=report['status'],adapter_sha256=EXPECTED_ADAPTER_SHA256,
    source_package_sha256=EXPECTED_PACKAGE_SHA256),indent=2),encoding='utf-8')
display(FileLink(str(target)));display(FileLink(str(receipt)))
print('Giữ session GPU chạy. Không dán Secret vào chat.')
'''

def build(notebook_path, input_path, output, thumbnail=None):
    original=json.loads(notebook_path.read_text(encoding='utf-8-sig'))
    codes={c['id']:''.join(c['source']) for c in original['cells'] if c['cell_type']=='code'}
    # Read only literal constants; never execute the old bootstrap on the build machine.
    import ast
    constants={}
    for node in ast.parse(codes['input']).body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name):
            try:constants[node.targets[0].id]=ast.literal_eval(node.value)
            except (ValueError,TypeError):pass
    package_hash=hashlib.sha256(input_path.read_bytes()).hexdigest()
    if package_hash!=constants['EXPECTED_PACKAGE_SHA256']:raise ValueError('Package hash mismatch')
    with zipfile.ZipFile(input_path) as archive:
        mapping=constants['FILE_MAP']
        if set(archive.namelist())!=set(mapping.values()):raise ValueError('Input inventory mismatch')
        manifest_bytes=archive.read(mapping['manifest.json'])
        if hashlib.sha256(manifest_bytes).hexdigest()!=constants['EXPECTED_MANIFEST_SHA256']:raise ValueError('Manifest mismatch')
        manifest=json.loads(manifest_bytes)
        if manifest['adapter_sha256']!=constants['EXPECTED_ADAPTER_SHA256']:raise ValueError('Adapter identity mismatch')
        for name,info in manifest['files'].items():
            data=archive.read(mapping[name])
            if len(data)!=info['size_bytes'] or hashlib.sha256(data).hexdigest()!=info['sha256']:
                raise ValueError('Corrupted file: '+name)
    output.mkdir(parents=True,exist_ok=True)
    input_name='ayo-dual-model-serving-input.zip'
    target=output/input_name
    shutil.copyfile(input_path,target)
    asset_name='ohayo-ayo-thumbnail.png'
    if thumbnail is not None:
        with zipfile.ZipFile(target,'a',zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(asset_name,thumbnail.read_bytes())
    delivery_hash=hashlib.sha256(target.read_bytes()).hexdigest()
    bootstrap=codes['input'].replace(constants['ARCHIVE_NAME'],input_name)
    bootstrap=bootstrap.replace(package_hash,delivery_hash)
    if thumbnail is not None:
        bootstrap=bootstrap.replace(
            'if set(names) != wanted or len(names) != len(wanted):',
            "if set(names) != wanted | {'ohayo-ayo-thumbnail.png'} or len(names) != len(wanted)+1:")
    extension=cell_source().split('_profile_report, _profile_report_path =')[0]
    extension=extension.replace('print("Gateway updated; the LMS model combobox still needs request routing. No training performed.")',
                              'print("DUAL_MODEL_READY: Ayo-Noob-1.0 + Qwen2.5 7B NF4. Chay cell 3 de kiem thu.")')
    cells=[dict(cell_type='markdown',id='guide',metadata={},source=[
        '# OHAYO · Ayo-Noob-1.0 và Qwen2.5 7B NF4\n',
        'Bật GPU T4 x2, Internet; thêm dataset chứa ayo-dual-model-serving-input.zip và checkpoint ohayo-qwen2-5-7b-nf4-checkpoint đã có. Bật NGROK_AUTHTOKEN và OHAYO_INFERENCE_TOKEN đang dùng.\n',
        'Dừng session cũ đang giữ cùng miền ngrok. Chạy notebook này trong session Python mới, lần lượt 4 code cell. Cell 2 nạp Qwen và adapter một lần trên mỗi GPU, sau đó bật hai profile dùng chung trọng số. Không huấn luyện.\n',
        'Cell 3 kiểm thử thật cả hai profile: hỏi đáp và citation, lịch sử hỏi đáp, kiến thức tổng quát, gợi ý, thiếu căn cứ, tóm tắt map/reduce và hai yêu cầu đồng thời. Đây là kiểm thử chức năng bằng văn bản ngắn tổng hợp, không thay thế benchmark chất lượng hoặc kiểm quyền LMS.\n',
        'Cell 4 xuất ZIP + receipt dù PASS hay FAIL. Giữ session để backend sử dụng. Khi URL và Secret không đổi, backend local đã được cập nhật sẽ nhận cả hai mô hình; nếu URL đổi phải cập nhật kết nối backend.\n'])]
    if thumbnail is not None:
        cells[0]['source'].insert(1,'![OHAYO — cùng Ayo học tập](attachment:ohayo-ayo-thumbnail.png)\n\n')
        cells[0]['attachments']={asset_name:{'image/png':base64.b64encode(thumbnail.read_bytes()).decode('ascii')}}
    for ident,code in [('input',bootstrap),('start',codes['start']+'\n'+extension),('verify',SMOKE),('export',EXPORT)]:
        compile(code,ident,'exec')
        cells.append(dict(cell_type='code',id=ident,metadata={},execution_count=None,outputs=[],source=code.splitlines(keepends=True)))
    notebook=dict(nbformat=4,nbformat_minor=5,metadata=copy.deepcopy(original['metadata']),cells=cells)
    path=output/'OHAYO-Hai-model-Qwen-va-Ayo-Noob-1.0.ipynb'
    path.write_text(json.dumps(notebook,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
    receipt=dict(status='PREPARED_GPU_EXECUTION_PENDING',adapter_sha256=constants['EXPECTED_ADAPTER_SHA256'],
                 input_sha256=delivery_hash,notebook_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                 code_cells=4,training=False)
    (output/'delivery-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--notebook',type=Path,required=True)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--thumbnail',type=Path)
    args=parser.parse_args()
    build(args.notebook,args.input,args.output,args.thumbnail)
