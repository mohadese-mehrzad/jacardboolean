"""this program gets the files in data folder(they can be pdf,word,text)
then it can find where is the word that you want,
you can have AND,OR,NOT (uppercase) between your queries
also you can search and as a query
"""

import os
import re
from collections import defaultdict
from docx import Document as DocxDocument
from pypdf import PdfReader

def read_txt(path):
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()

def read_docx(path):
    doc = DocxDocument(path)
    parts = []
    for p in doc.paragraphs:
        t = (p.text or "").strip()
        if t:
            parts.append(t)
    return "\n".join(parts)

def read_pdf(path):
    reader = PdfReader(path)
    parts = []
    for page in reader.pages:
        t = (page.extract_text() or "").strip()
        if t:
            parts.append(t)
    return "\n".join(parts)

def load_docs(folder="data"):
    docs = []
    doc_id = 0
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue

        ext = os.path.splitext(name)[1].lower()
        try:
            if ext == ".txt":
                text = read_txt(path)
            elif ext == ".docx":
                text = read_docx(path)
            elif ext == ".pdf":
                text = read_pdf(path)
            else:
                continue
        except Exception as e:
            print("Error reading", name, ":", e)
            continue

        text = (text or "").strip()
        if not text:
            continue

        docs.append({"id": doc_id, "title": name, "text": text})
        doc_id += 1
    return docs

def tokenize(text):
    return re.findall(r"\w+", text.lower(), flags=re.UNICODE)

def build_indexes(docs):
    inv = defaultdict(set)
    doc_terms = []
    for d in docs:
        terms = set(tokenize(d["text"]))
        doc_terms.append(terms)
        for t in terms:
            inv[t].add(d["id"])
    return inv, doc_terms

def tokenize_query(q):
    raw = re.findall(r"\(|\)|AND|OR|NOT|\w+", q, flags=re.UNICODE)
    tokens = []
    for t in raw:
        if t in ("AND", "OR", "NOT", "(", ")"):
            tokens.append(t)          
        else:
            tokens.append(t.lower())  
    return tokens

def add_implicit_and(tokens):
    def is_term(x):
        return x not in ("AND", "OR", "NOT", "(", ")")

    out = []
    for i, tok in enumerate(tokens):
        if i > 0:
            prev = tokens[i - 1]
            if (is_term(prev) or prev == ")") and (is_term(tok) or tok in ("(", "NOT")):
                out.append("AND")
        out.append(tok)
    return out

def to_rpn(tokens):
    prec = {"NOT": 3, "AND": 2, "OR": 1}
    assoc_right = {"NOT"}

    def is_op(x):
        return x in prec

    out, stack = [], []
    for tok in tokens:
        if tok == "(":
            stack.append(tok)
        elif tok == ")":
            while stack and stack[-1] != "(":
                out.append(stack.pop())
            if not stack:
                raise ValueError("Mismatched parentheses")
            stack.pop()
        elif is_op(tok):
            while stack and is_op(stack[-1]):
                top = stack[-1]
                if (tok not in assoc_right and prec[tok] <= prec[top]) or (tok in assoc_right and prec[tok] < prec[top]):
                    out.append(stack.pop())
                else:
                    break
            stack.append(tok)
        else:
            out.append(tok)

    while stack:
        if stack[-1] in ("(", ")"):
            raise ValueError("Mismatched parentheses")
        out.append(stack.pop())
    return out

def eval_rpn(rpn, inv, universe):
    stack = []
    for tok in rpn:
        if tok in ("AND", "OR", "NOT"):
            if tok == "NOT":
                if not stack:
                    raise ValueError("NOT missing operand")
                a = stack.pop()
                stack.append(universe - a)
            else:
                if len(stack) < 2:
                    raise ValueError(tok + " missing operands")
                b = stack.pop()
                a = stack.pop()
                stack.append(a & b if tok == "AND" else a | b)
        else:
            stack.append(set(inv.get(tok, set())))

    if len(stack) != 1:
        raise ValueError("Invalid query")
    return stack[0]

def boolean_filter(query, inv, universe):
    tokens = add_implicit_and(tokenize_query(query))
    rpn = to_rpn(tokens)
    matched = eval_rpn(rpn, inv, universe)
    terms = [t for t in tokens if t not in ("AND", "OR", "NOT", "(", ")")]
    return matched, terms

def jaccard(qset, dset):
    inter = len(qset & dset)
    if inter == 0:
        return 0.0
    return inter / len(qset | dset)

def main():
    if not os.path.isdir("data"):
        print("Missing data/ folder")
        return

    docs = load_docs("data")
    if not docs:
        print("No .txt/.docx/.pdf files found in data/")
        return

    inv, doc_terms = build_indexes(docs)
    universe = set(d["id"] for d in docs)

    print("Ready. Use AND/OR/NOT and parentheses. Type 'exit' to quit.\n")

    while True:
        q = input("Query> ").strip()
        if q.lower() in ("exit", "quit"):
            break
        if not q:
            continue

        try:
            matched, qterms = boolean_filter(q, inv, universe)
        except ValueError as e:
            print("Query error:", e)
            continue
        print("\nTerm presence:")
        seen = set()
        for t in qterms:
            if t in seen:
                continue
            seen.add(t)
            ids = sorted(inv.get(t, set()))
            titles = [docs[i]["title"] for i in ids]
            print(" ", t, "->", titles)

        qset = set(qterms)
        scored = [(doc_id, jaccard(qset, doc_terms[doc_id])) for doc_id in matched]
        scored.sort(key=lambda x: x[1], reverse=True)

        print("\nTop results (Jaccard):")
        if not scored:
            print(" (none)")
        else:
            for rank, (doc_id, s) in enumerate(scored[:10], start=1):
                print(f" {rank:02d}) {docs[doc_id]['title']}  score={s:.4f}")
        print()

if __name__ == "__main__":
    main()
