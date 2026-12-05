"""Export a compute-only notebook cell: providers and GPU limits, no RAG prompt bundle."""
import argparse
import ast
import copy
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CELL_ID='ohayo-backend-inference-v1'


def provider_bundle():
    paths=[ROOT/'backend/apps/__init__.py',ROOT/'backend/apps/ai/__init__.py']
    paths.extend(sorted((ROOT/'backend/apps/ai/providers').glob('*.py')))
    files={path.relative_to(ROOT).as_posix():path.read_text(encoding='utf-8') for path in paths}
    return dict(files=files,manifest=dict(files={name:hashlib.sha256(content.encode()).hexdigest() for name,content in files.items()}))


def cell_source():
    text=(ROOT/'scripts/kaggle_model_profiles.py').read_text(encoding='utf-8')
    selected=[]
    for node in ast.parse(text).body:
        include=isinstance(node,(ast.Import,ast.ImportFrom))
        if isinstance(node,ast.Assign):
            include=any(isinstance(target,ast.Name) and target.id in ('PROFILES','REQUEST_PROFILE','REQUEST_DEVICE') for target in node.targets)
        if isinstance(node,(ast.ClassDef,ast.FunctionDef)):
            include=node.name in ('ProfileReplica','ProfileProvider','profile_handler','load_profile_bundle')
        if include:selected.append(ast.get_source_segment(text,node))
    helper='\n\n'.join(selected)+'\n\n'+(ROOT/'scripts/kaggle_backend_inference_cell.py').read_text(encoding='utf-8')
    gateway=(ROOT/'backend/apps/ai/completion_gateway.py').read_text(encoding='utf-8')
    bundle=provider_bundle()
    signature=hashlib.sha256((helper+gateway+json.dumps(bundle['manifest'],sort_keys=True)).encode()).hexdigest()
    source=('# OHAYO_BACKEND_INFERENCE_V1: warm-start compute service, no production prompts.\n'
        '_completion_bundle = '+repr(bundle)+'\n'
        '_completion_helper = '+repr(helper)+'\n'
        '_completion_gateway = '+repr(gateway)+'\n'
        '_completion_signature = '+repr(signature)+'\n'
        '_completion_module = {}\n'
        "exec(compile(_completion_helper, 'ohayo-compute-service', 'exec'), _completion_module)\n"
        '_completion_state = _completion_module["install_completion_service"](globals(),_completion_bundle,_completion_gateway,_completion_signature)\n'
        'print("COMPLETION_GATEWAY_READY | completion_v1 | base_rag + tuned_rag | replicas=2 | loaded models preserved")\n'
        'print("AI_GENERATOR=apps.ai.backend_inference.generate_answer")\n'
        'print("AI_INFERENCE_URL=" + _completion_state["service"]["url"])\n'
        '_completion_report, _completion_report_path = _completion_module["smoke_completion_service"](_completion_state)\n'
        'from IPython.display import FileLink, display\n'
        'display(FileLink(str(_completion_report_path)))\n')
    compile(source,CELL_ID,'exec')
    if 'Quy tắc xử lý question' in source or 'GUARDED_SYSTEM' in source:
        raise ValueError('Academic policy unexpectedly embedded in compute cell')
    return source


def extended_notebook(notebook):
    updated=copy.deepcopy(notebook)
    replaced={'ohayo-model-profiles-v1','ohayo-model-profiles-guide',CELL_ID,'ohayo-backend-inference-guide'}
    updated['cells']=[cell for cell in updated['cells'] if cell.get('id') not in replaced]
    updated['cells'].extend([
        dict(cell_type='markdown',id='ohayo-backend-inference-guide',metadata={},source=[
            '## Gateway suy luận — backend LMS quản lý prompt\n',
            'Nếu Noob đã chạy trên T4 x2, chạy **riêng cell cuối này**, không restart, không Run All. '
            'Với phiên mới: chạy các cell cũ để nạp Noob, sau đó chạy cell cuối. Cell giữ hai bản model đã nạp và URL hiện tại.\n\n',
            'Cell này thay cell chia Base/Noob cũ. Nó chỉ phục vụ `/completion`: đếm token hoặc sinh raw ModelOutput từ messages do BE gửi. '
            'Prompt học thuật, retrieval, memory, sửa định dạng, tóm tắt, hint và citation do BE quản lý. '
            'Base tắt LoRA trong từng request, Noob bật LoRA; cùng GPU được khóa riêng.\n\n',
            'Đợi `COMPLETION_GATEWAY_READY` rồi kết quả `COMPLETION_GPU_SMOKE_PASSED` hoặc FAILED. '
            'Lượt smoke chỉ kiểm tokenizer/sinh thô trên hai profile; chưa phải kiểm chất lượng RAG. '
            'Tải JSON riêng tư ở cuối cell, không công bố raw output hoặc Secret.\n\n',
            'Sau khi smoke đạt, backend cần `AI_GENERATOR=apps.ai.backend_inference.generate_answer`, '
            'giữ URL và Secret. Gateway cũ `/generate` không còn được dùng; không fallback sang prompt trong notebook.\n']),
        dict(cell_type='code',id=CELL_ID,metadata={},execution_count=None,outputs=[],source=cell_source().splitlines(keepends=True))])
    return updated


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--export-cell',type=Path)
    args=parser.parse_args()
    if args.source.resolve()==args.output.resolve():parser.error('Stage output separately; retain a backup')
    updated=extended_notebook(json.loads(args.source.read_text(encoding='utf-8-sig')))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(updated,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
    if args.export_cell:args.export_cell.write_text(cell_source(),encoding='utf-8')
    print('COMPUTE_CELL_EXPORTED:',args.output)
