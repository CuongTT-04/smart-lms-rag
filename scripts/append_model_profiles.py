"""Append one self-contained, warm-start Base/Noob cell; preserve earlier evidence."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CELL_ID = 'ohayo-model-profiles-v1'


def source_bundle():
    files = [ROOT/'backend/apps/__init__.py', ROOT/'backend/apps/ai/__init__.py']
    files.append(ROOT/'backend/apps/ai/completion_gateway.py')
    for directory in ('providers', 'prompts', 'rag'):
        files.extend(path for path in sorted((ROOT/'backend/apps/ai'/directory).glob('*.py'))
                     if path.name != 'natural_tutoring.py')
    payloads = {path.relative_to(ROOT).as_posix():path.read_text(encoding='utf-8') for path in files}
    return dict(files=payloads, manifest=dict(files={name:hashlib.sha256(text.encode()).hexdigest()
                                                   for name,text in payloads.items()}))


def cell_source():
    bundle = source_bundle()
    helper = (ROOT/'scripts/kaggle_model_profiles.py').read_text(encoding='utf-8')
    gateway = (ROOT/'backend/apps/ai/inference_gateway.py').read_text(encoding='utf-8')
    signature = hashlib.sha256((helper+gateway+json.dumps(bundle['manifest'],sort_keys=True)).encode()).hexdigest()
    code = ('# OHAYO_MODEL_PROFILES_V1 - run this cell after Noob T4 x2 is ready.\n'
            '_profile_bundle = '+repr(bundle)+'\n'
            '_profile_gateway_source = '+repr(gateway)+'\n'
            '_profile_helper_source = '+repr(helper)+'\n'
            '_profile_signature = '+repr(signature)+'\n'
            '_profile_module = {}\n'
            "exec(compile(_profile_helper_source, 'ohayo-model-profiles', 'exec'), _profile_module)\n"
            '_profile_state = _profile_module["install_profiles"](globals(), _profile_bundle, _profile_gateway_source, _profile_signature)\n'
            'print("MODEL_PROFILES_READY | base_rag + tuned_rag | replicas=2 | existing model objects preserved")\n'
            'print("AI_INFERENCE_URL=" + _profile_state["service"]["url"])\n'
            'print("Select each request with header X-OHAYO-Model-Profile: base_rag or tuned_rag; default=tuned_rag.")\n'
            'print("Gateway updated; the LMS model combobox still needs request routing. No training performed.")\n'
            '_profile_report, _profile_report_path = _profile_module["smoke_profiles"](_profile_state)\n'
            'from IPython.display import FileLink, display\n'
            'display(FileLink(str(_profile_report_path)))\n')
    compile(code, CELL_ID, 'exec')
    return code


def extended_notebook(notebook):
    if any(cell.get('id') == CELL_ID for cell in notebook['cells']):
        raise ValueError('Profile cell already exists; original cells were not overwritten')
    result = copy.deepcopy(notebook)
    result['cells'].extend([
        dict(cell_type='markdown', id='ohayo-model-profiles-guide', metadata={}, source=[
            '## Base RAG và Noob trong cùng phiên T4 x2\n',
            'Sau khi cell khởi động Noob báo SẴN SÀNG, chạy **riêng cell mới bên dưới**. '
            'Không restart và không Run All khi hai model đã nạp. Nếu mở phiên mới, chạy các cell cũ 1–4 trước, rồi cell này.\n\n',
            'Cell giữ nguyên hai bản Qwen trên hai GPU. Base tắt LoRA trong phạm vi yêu cầu; Noob bật LoRA. '
            'Hai yêu cầu có thể chạy song song trên hai GPU; cùng một GPU được khóa để không lẫn trạng thái. '
            'Cell bổ sung gateway/pipeline hỗ trợ cả QA, general, memory và summary; giữ kiểm quyền/truy xuất ở LMS.\n\n',
            'Không gửi câu hỏi khác trong lúc cập nhật. URL, Secret và trọng số đang nạp được giữ lại. '
            'Yêu cầu không có header chọn model vẫn dùng Noob. Gọi API với '
            '`X-OHAYO-Model-Profile: base_rag` hoặc `tuned_rag`; đây chưa phải kết nối combobox model trên web.\n\n',
            '`MODEL_PROFILES_READY` chỉ xác nhận đã cài dịch vụ; phải xem tiếp '
            '`MODEL_PROFILE_SMOKE_PASSED` hoặc `MODEL_PROFILE_SMOKE_FAILED`. '
            'Kiểm thử chạy model thật cho QA, general, memory, summary và hai yêu cầu đồng thời. '
            'Dữ liệu thử là nội dung ALU tổng hợp, không phải toàn bộ học liệu hoặc nghiệm thu chất lượng.\n\n',
            'Tải JSON riêng tư bằng link cuối cell và gửi lại để đối chiếu. Không công bố raw output/Secret. '
            'Phép kiểm này không tự khẳng định logits bằng Base nạp độc lập.\n']),
        dict(cell_type='code', id=CELL_ID, metadata={}, execution_count=None, outputs=[],
             source=cell_source().splitlines(keepends=True)),
    ])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--export-cell', type=Path)
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error('Stage a separate output first; keep a backup of the original')
    notebook = json.loads(args.source.read_text(encoding='utf-8-sig'))
    updated = extended_notebook(notebook)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(updated,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
    if args.export_cell:
        args.export_cell.write_text(cell_source(),encoding='utf-8')
    print('APPENDED_PROFILE_CELL:',args.output)
