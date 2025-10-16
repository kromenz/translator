import os
import sys
import re
import argparse
from typing import List, Tuple
from tqdm import tqdm

# Argos
try:
    import argostranslate.package
    import argostranslate.translate
    ARGOS_AVAILABLE = True
except Exception:
    ARGOS_AVAILABLE = False

# Optional file libs
try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None

try:
    import docx
except Exception:
    docx = None

# ---------------------------
# SRT helpers
# ---------------------------
def parse_srt(text: str) -> List[Tuple[str,str,str]]:
    blocks = re.split(r'\n\s*\n', text.strip(), flags=re.MULTILINE)
    parsed = []
    for blk in blocks:
        lines = blk.splitlines()
        if len(lines) >= 3 and re.match(r'^\d+$', lines[0]):
            idx = lines[0]
            times = lines[1]
            body = "\n".join(lines[2:])
            parsed.append((idx, times, body))
        else:
            parsed.append(("", "", blk))
    return parsed

def render_srt(parsed: List[Tuple[str,str,str]]) -> str:
    out_blocks = []
    for idx, times, body in parsed:
        if idx:
            out_blocks.append(f"{idx}\n{times}\n{body}")
        else:
            out_blocks.append(body)
    return "\n\n".join(out_blocks)

# ---------------------------
# Chunking
# ---------------------------
def chunk_text(text: str, max_chars: int = 900) -> List[str]:
    text = text.replace("\r\n", "\n")
    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        return []
    chunks = []
    current = ""
    for p in paragraphs:
        if len(current) + len(p) + 2 <= max_chars:
            current = (current + "\n\n" + p).strip()
        else:
            if current:
                chunks.append(current)
            if len(p) <= max_chars:
                current = p
            else:
                sentences = re.split(r'(?<=[\.\?\!]\s)', p)
                cur2 = ""
                for s in sentences:
                    if len(cur2) + len(s) <= max_chars:
                        cur2 = (cur2 + " " + s).strip()
                    else:
                        if cur2:
                            chunks.append(cur2)
                        if len(s) <= max_chars:
                            cur2 = s
                        else:
                            for i in range(0, len(s), max_chars):
                                chunks.append(s[i:i+max_chars])
                            cur2 = ""
                if cur2:
                    current = cur2
                else:
                    current = ""
    if current:
        chunks.append(current)
    return chunks

# ---------------------------
# Argos translator (uses Language.get_translation)
# ---------------------------
class ArgosTranslator:
    def __init__(self, from_code="en", to_code="pt"):
        if not ARGOS_AVAILABLE:
            raise RuntimeError("argostranslate não está instalado no ambiente. Executa: pip install argostranslate")
        print("[INFO] A descobrir línguas instaladas (Argos)...")
        langs = argostranslate.translate.get_installed_languages()
        self.from_lang = next((l for l in langs if l.code == from_code), None)
        self.to_lang = next((l for l in langs if l.code == to_code), None)
        if not self.from_lang or not self.to_lang:
            raise RuntimeError(f"Nenhum par de línguas instalado para {from_code}->{to_code}. Instala o .argosmodel primeiro.")
        print(f"[INFO] Encontrado: {self.from_lang.name} ({self.from_lang.code}) -> {self.to_lang.name} ({self.to_lang.code})")

        # get_translation at Language level (works na tua instalação)
        try:
            self.translation = self.from_lang.get_translation(self.to_lang)
            print(f"[INFO] Obtido objecto de tradução: {self.translation}")
            # sanity test
            test_out = self.translation.translate("Test")
            print(f"[DEBUG] Test translation sample: 'Test' -> '{test_out}'")
        except Exception as e:
            raise RuntimeError("Falha ao obter translation object via from_lang.get_translation: " + str(e))

    def translate_chunks(self, chunks: List[str]) -> List[str]:
        out = []
        print(f"[INFO] Traduzindo {len(chunks)} chunks...")
        for c in tqdm(chunks, desc="Argos chunks"):
            if not c.strip():
                out.append(c)
                continue
            try:
                out.append(self.translation.translate(c))
            except Exception as e:
                print("[WARN] Erro a traduzir chunk — a tentar partes menores:", e)
                sub = chunk_text(c, max_chars=500)
                sub_out = []
                for s in sub:
                    sub_out.append(self.translation.translate(s))
                out.append("\n".join(sub_out))
        print("[INFO] Tradução concluída.")
        return out

# ---------------------------
# File I/O helpers
# ---------------------------
def read_text_file(path: str) -> str:
    print(f"[STEP] Ler: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def write_text_file(path: str, text: str):
    print(f"[STEP] Gravar: {path}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)

def extract_text_from_pdf(path: str) -> str:
    print(f"[STEP] Extrair texto de PDF: {path}")
    if PdfReader is None:
        raise RuntimeError("pypdf não instalado. pip install pypdf")
    reader = PdfReader(path)
    parts = []
    for i, p in enumerate(reader.pages):
        t = p.extract_text() or ""
        print(f"[DEBUG] Página {i} len={len(t)}")
        parts.append(t)
    joined = "\n\n".join(parts)
    print(f"[INFO] Texto extraído total: {len(joined)} chars")
    return joined

def read_docx_paragraphs(path: str) -> List[str]:
    print(f"[STEP] Ler DOCX: {path}")
    if docx is None:
        raise RuntimeError("python-docx não instalado. pip install python-docx")
    doc = docx.Document(path)
    return [p.text for p in doc.paragraphs]

def write_docx_paragraphs(path: str, paragraphs: List[str]):
    print(f"[STEP] Gravar DOCX: {path}")
    if docx is None:
        raise RuntimeError("python-docx não instalado. pip install python-docx")
    new = docx.Document()
    for p in paragraphs:
        new.add_paragraph(p)
    new.save(path)

# ---------------------------
# High-level flows
# ---------------------------
def translate_text_file(in_path, out_path, translator: ArgosTranslator, chunk_chars: int):
    text = read_text_file(in_path)
    chunks = chunk_text(text, max_chars=chunk_chars)
    print(f"[INFO] {len(chunks)} chunks gerados.")
    t_chunks = translator.translate_chunks(chunks)
    write_text_file(out_path, "\n\n".join(t_chunks))

def translate_md_file(in_path, out_path, translator: ArgosTranslator, chunk_chars: int):
    translate_text_file(in_path, out_path, translator, chunk_chars)

def translate_srt_file(in_path, out_path, translator: ArgosTranslator, chunk_chars:int):
    text = read_text_file(in_path)
    parsed = parse_srt(text)
    translated_parsed = []
    print(f"[INFO] {len(parsed)} blocos SRT")
    for idx, times, body in tqdm(parsed, desc="SRT blocks"):
        if not body.strip():
            translated_parsed.append((idx, times, body))
            continue
        chunks = chunk_text(body, max_chars=chunk_chars)
        t_chunks = translator.translate_chunks(chunks)
        translated_body = "\n".join(t_chunks)
        translated_parsed.append((idx, times, translated_body))
    result = render_srt(translated_parsed)
    write_text_file(out_path, result)

def translate_docx_file(in_path, out_path, translator: ArgosTranslator, chunk_chars:int):
    paras = read_docx_paragraphs(in_path)
    print(f"[INFO] {len(paras)} parágrafos lidos.")
    joined = "\n\n".join(paras)
    chunks = chunk_text(joined, max_chars=chunk_chars)
    t_chunks = translator.translate_chunks(chunks)
    translated_joined = "\n\n".join(t_chunks)
    new_paras = [p.strip() for p in translated_joined.split("\n\n")]
    write_docx_paragraphs(out_path, new_paras)

def translate_pdf_file(in_path, out_path, translator: ArgosTranslator, chunk_chars:int):
    text = extract_text_from_pdf(in_path)
    if not text.strip():
        raise RuntimeError("PDF sem texto extractável (talvez escaneado). Faz OCR primeiro.")
    chunks = chunk_text(text, max_chars=chunk_chars)
    t_chunks = translator.translate_chunks(chunks)
    write_text_file(out_path, "\n\n".join(t_chunks))

# ---------------------------
# CLI wiring
# ---------------------------
EXT_TO_HANDLER = {
    ".txt": translate_text_file,
    ".md": translate_md_file,
    ".srt": translate_srt_file,
    ".docx": translate_docx_file,
    ".pdf": translate_pdf_file,
}

def out_filename_for(in_path: str) -> str:
    base, ext = os.path.splitext(in_path)
    if ext.lower() == ".pdf":
        return f"{base}_pt-PT.txt"
    return f"{base}_pt-PT{ext}"

def install_model_if_requested(path: str):
    if not os.path.isfile(path):
        raise RuntimeError(f"Ficheiro de modelo não encontrado: {path}")
    print(f"[INFO] A instalar .argosmodel a partir de: {path}")
    argostranslate.package.install_from_path(path)
    print("[INFO] Instalação concluída.")

def main():
    parser = argparse.ArgumentParser(description="Traduz ficheiros offline (EN -> PT) com Argos Translate")
    parser.add_argument("input", help="Ficheiro de entrada")
    parser.add_argument("--chunk-chars", type=int, default=900, help="Máx caracteres por chunk (padrão 900)")
    parser.add_argument("--install-model-file", help="Caminho para um .argosmodel para instalar automaticamente (opcional)")
    args = parser.parse_args()

    in_path = args.input
    if not os.path.isfile(in_path):
        print("[ERROR] Ficheiro de entrada não encontrado:", in_path); return

    if args.install_model_file:
        try:
            install_model_if_requested(args.install_model_file)
        except Exception as e:
            print("[ERROR] Falha ao instalar .argosmodel:", e)
            return

    try:
        translator = ArgosTranslator(from_code="en", to_code="pt")
    except Exception as e:
        print("[ERROR] Não foi possível inicializar o tradutor Argos:", e)
        print("[ACTION] Se não instalaste um .argosmodel, descarrega um em:")
        print("  https://data.argosopentech.com/argospm/v1/translate-en_pt-1_9.argosmodel")
        return

    _, ext = os.path.splitext(in_path)
    ext = ext.lower()
    handler = EXT_TO_HANDLER.get(ext)
    if not handler:
        print("[ERROR] Extensão não suportada:", ext); return

    out_path = out_filename_for(in_path)
    print(f"[INFO] A traduzir {in_path} -> {out_path}")
    try:
        handler(in_path, out_path, translator, chunk_chars=args.chunk_chars)
        print("[SUCCESS] Tradução concluída. Ficheiro gerado:", out_path)
    except Exception as e:
        print("[ERROR] Erro durante tradução:", e)

if __name__ == "__main__":
    main()
