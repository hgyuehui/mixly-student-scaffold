#!/usr/bin/env python3
import re

TOKEN_RE=re.compile(r'''\s*(?:
    (?P<number>0x[0-9A-Fa-f]+|\d+(?:\.\d+)?)|
    (?P<string>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|
    (?P<ident>[A-Za-z_]\w*)|
    (?P<op>==|!=|<=|>=|&&|\|\||<<|>>|\+\+|--|->|[+\-*/%<>&|^!~.=(),])
)''',re.X)

PRECEDENCE={'||':1,'&&':2,'|':3,'^':4,'&':5,'==':6,'!=':6,'<':7,'<=':7,'>':7,'>=':7,'<<':8,'>>':8,'+':9,'-':9,'*':10,'/':10,'%':10}

class Parser:
    def __init__(self,text):
        self.text=text; self.tokens=[]
        pos=0
        while pos<len(text):
            m=TOKEN_RE.match(text,pos)
            if not m: raise ValueError(f'unsupported token near {text[pos:pos+20]!r}')
            typ=m.lastgroup; val=m.group(typ); self.tokens.append((typ,val)); pos=m.end()
        self.i=0
    def peek(self,val=None):
        if self.i>=len(self.tokens): return None if val is None else False
        return self.tokens[self.i] if val is None else self.tokens[self.i][1]==val
    def pop(self,val=None):
        if self.i>=len(self.tokens): raise ValueError('unexpected end')
        tok=self.tokens[self.i]
        if val is not None and tok[1]!=val: raise ValueError(f'expected {val}, got {tok[1]}')
        self.i+=1; return tok
    def parse(self):
        out=self.expr(0)
        if self.i!=len(self.tokens): raise ValueError(f'unparsed token {self.tokens[self.i]}')
        return out
    def expr(self,minp):
        left=self.unary()
        while self.i<len(self.tokens):
            op=self.tokens[self.i][1]; p=PRECEDENCE.get(op)
            if p is None or p<minp: break
            self.i+=1; right=self.expr(p+1)
            left={'kind':'binary','op':op,'left':left,'right':right}
        return left
    def unary(self):
        if self.peek() and self.peek()[1] in ('!','~','+','-'):
            op=self.pop()[1]; return {'kind':'unary','op':op,'operand':self.unary()}
        return self.postfix()
    def postfix(self):
        node=self.primary()
        while self.i<len(self.tokens):
            if self.peek('.') or self.peek('->'):
                op=self.pop()[1]; name=self.pop()[1]
                node={'kind':'member','object':node,'member':name,'access':op}
                continue
            if self.peek('('):
                self.pop('('); args=[]
                if not self.peek(')'):
                    while True:
                        args.append(self.expr(0))
                        if self.peek(','): self.pop(','); continue
                        break
                self.pop(')')
                node={'kind':'call_expr','callee':node,'args':args}
                continue
            break
        return node
    def primary(self):
        typ,val=self.pop()
        if typ=='number': return {'kind':'number','value':val}
        if typ=='string': return {'kind':'string','value':val[1:-1]}
        if typ=='ident': return {'kind':'identifier','name':val}
        if val=='(':
            n=self.expr(0); self.pop(')'); return n
        raise ValueError(f'unsupported primary {val}')

def parse_expression(text):
    try:
        ast=Parser(text.strip()).parse(); ast['source']=text.strip(); return ast
    except Exception as e:
        return {'kind':'raw_expr','source':text.strip(),'error':str(e)}

def walk_expr(node):
    if not isinstance(node,dict): return
    yield node
    for k in ('left','right','operand','object','callee'):
        if isinstance(node.get(k),dict): yield from walk_expr(node[k])
    for a in node.get('args',[]) or []:
        if isinstance(a,dict): yield from walk_expr(a)
