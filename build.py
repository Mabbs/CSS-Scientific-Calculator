"""Build the standalone calculator. Python emits wiring, never evaluates user input."""
from html import escape
from pathlib import Path
import argparse
import re

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / 'CSS-Scientific-Calculator.html'
DEPTH, UNDO, HISTORY = 5, 6, 5
STEPS = 64  # In the optional WebKit build only. Two DOM levels per keypress.


def v(key):
    return f'var(--{key})'


def choose(key, cases, default):
    return 'if(' + ''.join(f'style(--{key}:{k}):{val};' for k, val in cases.items()) + f'else:{default})'


def when(key, val, yes, no):
    return choose(key, {val:yes}, no)


def quotient(value, divisor):
    # WebKit can round(down,1e11 / 1e11) to 0. Remove the remainder
    # before dividing, then round the (mathematically integral) quotient.
    return f'round(round(down,{value},{divisor}) / {divisor})'


class Circuit:
    def __init__(self):
        self.rules = []
        self.branches = []
        self.registers = {}

    def put(self, key, expr):
        self.rules.append(f'  --{key}: {expr};')

    def reg(self, key, initial, expr):
        self.registers[key] = initial
        self.put('n' + key, expr)

    def branch(self, start, buttons):
        # All conditions are on the parent (the physical button), so Blink
        # doesn't have to evaluate inactive arithmetic on ordinary digit taps.
        check = ' or '.join(f'style(--button:{k})' for k in buttons)
        self.branches.append('@container '+check+'{.engine{\n'+'\n'.join(self.rules[start:])+'\n}}')
        del self.rules[start:]

    def tape_rules(self):
        # Every port reads the parent's computed outputs. Its child .tick
        # can now reuse the same variable names without a dependency cycle.
        # Unused ports pass the result through unchanged, including errors.
        save = ''.join(f'--old-{k}:var(--n{k});' for k in self.registers)
        load = [f'  --{k}:var(--old-{k},{initial});' for k, initial in self.registers.items()]
        return ['.port,.tick{display:contents}', '.port{--button:skip}',
                '.slot:has(>:checked) + .port{--cursor:var(--next);'+save+'}',
                '@container not style(--button:skip){.tick{\n'+'\n'.join(load+self.rules)+'\n}}',
                *(rule.replace('.engine{', '.tick{') for rule in self.branches)]

    def animation_rules(self):
        # The new radio selects the previous bank to pause (capture) and a
        # different frozen bank to read. The third bank runs with constant
        # inputs. No timer or key-release delay is needed between presses.
        out = ['.engine {\n' + '\n'.join(self.rules) + '\n}', *self.branches,
               '.engine {animation:'+','.join(f'{bank} 86400s steps(1,end) infinite paused' for bank in 'abc')+'}']
        for i, (active, read, write) in enumerate(('abc', 'bca', 'cab')):
            decl = [f'animation-play-state:{",".join("running" if j == i else "paused" for j in range(3))};']
            frames = []
            for k, initial in self.registers.items():
                decl += [f'--{k}:var(--{read}-{k},{initial});',
                         f'--in-{write}-{k}:var(--n{k});']
                frames.append(f'--{active}-{k}:var(--in-{active}-{k},{initial});')
            out += ['@keyframes '+active+'{0%,100%{'+''.join(frames)+'}}',
                    '@container style(--bank:'+active+'){.engine{\n  '+'\n  '.join(decl)+'\n}}']
        return out

    def emit(self, tape):
        out = self.tape_rules() if tape else self.animation_rules()
        # Blink detects a cycle when it resolves nested calls to the same
        # function through custom properties. Give typed leaves unique names.
        code = '\n'.join(out)
        funcs = []
        def leaf(match):
            name = f'--i{len(funcs)}'
            funcs.append(f'@function {name}(--x <integer>) returns <integer>{{result:var(--x)}}')
            return name+'('
        code = re.sub(r'--int\(', leaf, code)
        return '\n'.join(funcs) + '\n' + code


def normalize(c, name, x, digits=14):
    """Keep calculations untyped. A typed CSS number serializes to only six
    significant digits in Blink. Bound the expression size between operations
    by capturing the rounded mantissa in exact, <= 6-digit integer chunks."""
    def put(s, expr): c.put(name+s, expr)
    def ref(s): return v(name+s)
    put('zero', f'--int(sign(abs({x})))')
    put('order', when(name+'zero', 0, 0,
        f'--int(clamp(-100,round(down,log(abs({x}),10) + 1e-13),100))'))
    put('scaled', f'round(abs({x}) * pow(10,{digits-1} - {ref("order")}))')
    put('carry', f'--int(max(0,sign({ref("scaled")} - {10**digits - 1})))')
    put('exp', f'--int(calc({ref("order")} + {ref("carry")}))')
    put('mant', f'calc({ref("scaled")} / pow(10,{ref("carry")}))')
    chunks = []
    for i in range(0, digits, 6):
        chunk = quotient(ref('mant'), f'1e{i}')
        put(f'g{i}', f'--int(mod({chunk},1e6))')
        chunks.append(f'{ref(f"g{i}")} * 1e{i}')
    put('abs', 'calc(' + ' + '.join(chunks) + ')')
    put('sign', f'--int(sign({x}))')
    put('', f'calc({ref("sign")} * {ref("abs")} * pow(10,{ref("exp")} - {digits-1}))')


def format_number(c, name, x):
    """12 digit LCD + a text equivalent for the history and continuation."""
    normalize(c, name, x, 12)
    def put(s, expr): c.put(name+s, expr)
    def ref(s): return v(name+s)
    put('sci', f'--int(max(0,sign({ref("exp")} - 11),sign(-6 - {ref("exp")})))')
    put('places', when(name+'sci',1,0,ref('exp')))
    put('point', f'--int(max(0,{ref("places")}))')
    put('mag', f'round({ref("abs")} * pow(10,min(0,{ref("places")})))')
    for i in range(12):
        digit = quotient(ref('mag'), f'1e{11-i}')
        put(f'd{i}', f'--int(mod({digit},10))')
    end = ref('point')
    for i in range(1,12):
        end = when(f'{name}d{i}',0,end,f'--int(max({i},{ref("point")}))')
    put('end',end)
    put('minus',when(name+'sign',-1,'"−"','""'))
    parts = [ref('minus')]
    for i in range(12):
        put(f'omit{i}', f'--int(max(0,sign({i} - {ref("end")})))')
        dot = when(name+'point',i-1,'"."','""') if i else '""'
        put(f't{i}', when(f'{name}omit{i}',1,'""',f'{dot} --digit({ref(f"d{i}")})'))
        parts.append(ref(f't{i}'))
    put('tens',f'--int(round(down,abs({ref("exp")}) / 10))')
    put('ones',f'--int(mod(abs({ref("exp")}),10))')
    put('eneg',f'--int(sign({ref("exp")}))')
    put('suffix', when(name+'sci',1, '"ᴇ" '+when(name+'eneg',-1,'"−"','"+"')+
          f' --digit({ref("tens")}) --digit({ref("ones")})','""'))
    put('text', ' '.join([*parts,ref('suffix')]))


def unary(c, name, fn, x):
    """Evaluate one unary key / function frame, with an explicit domain flag."""
    def put(s, expr): c.put(name+s, expr)
    def ref(s): return v(name+s)
    put('angle', f'calc({x} * var(--unit))')
    put('cos', f'cos({ref("angle")})')
    put('sin', f'sin({ref("angle")})')
    for f in ('cos','sin'):
        put(f+'tiny', f'--int(max(0,sign(1e-14 - abs({ref(f)}))))')
    put('sign',f'--int(sign({x}))')
    put('out',f'--int(max(0,sign(abs({x}) - 1)))')
    put('validlog',f'--int(max(0,sign({x})))')
    put('badfact',f'--int(max(sign(abs(mod({x},1))),sign({x} - 69),sign(0 - {x}),0))')
    put('error',choose(fn, {
        'sqrt':when(name+'sign',-1,'root','ok'),
        'recip':when(name+'sign',0,'zero','ok'),
        'tan':when(name+'costiny',1,'angle','ok'),
        **dict.fromkeys(('asin','acos'),when(name+'out',1,'inverse','ok')),
        **dict.fromkeys(('log','ln'),when(name+'validlog',0,'logarithm','ok')),
        'fact':when(name+'badfact',1,'factorial','ok')}, 'ok'))
    # The factorial is a product, not a table of answers. Keep the branch
    # out of the auto-close path: only the postfix button can request it.
    ops = {'sqrt':f'sqrt({x})', 'cbrt':f'calc(sign({x}) * pow(abs({x}),1 / 3))',
           'sin':when(name+'sintiny',1,0,ref('sin')),
           'cos':when(name+'costiny',1,0,ref('cos')),
           'tan':when(name+'sintiny',1,0,f'tan({ref("angle")})'),
           'log':f'log({x},10)', 'ln':f'log({x})', 'exp':f'exp({x})', 'ten':f'pow(10,{x})',
           **{f:f'calc({f}({x}) / var(--unit))' for f in ('asin','acos','atan')}}
    if name == 'post':
        ops.update(square=f'pow({x},2)', cube=f'pow({x},3)', recip=f'calc(1 / {x})',
                   pct=f'calc({x} * var(--percentBase) / 100)', neg=f'calc(-1 * {x})',
                   fact='calc('+' * '.join(f'max(1,{x} - {i})' for i in range(69))+')')
    put('val', choose(fn,ops,x))


def reduce(c, name, level, operand, prior_error):
    """Let CSS calc parse +, −, ×, ÷. Resolve the pending power first."""
    def put(s, expr): c.put(name+s,expr)
    def ref(s): return v(name+s)
    left, power, op, subtotal = (f'{key}{level}' for key in ('left','power','op','subtotal'))
    put('base',when(power,'off',1,v(power)))
    put('negative',f'--int(min(0,sign({ref("base")})))')
    put('fraction',f'--int(sign(abs(mod({operand},1))))')
    put('powerr',f'--int(max(0,min(1 - sign(abs({ref("base")})),sign(0 - {operand}))))')
    put('factor',when(power,'off',operand,f'pow({ref("base")},{operand})'))
    put('divzero',when(op,'div',f'--int(calc(1 - sign(abs({ref("factor")}))))',0))
    put('sequence',f'{v(left)} {ref("factor")}')
    # Cancellation can leave a few arithmetic guard bits (e.g. .1+.2-.3).
    # A *relative* threshold on addition/subtraction preserves tiny inputs.
    put('raw',f'calc({ref("sequence")})')
    put('cancel',choose(op,dict.fromkeys(('plus','minus'),
        f'--int(max(0,sign(abs({v(subtotal)}) * 6e-14 - abs({ref("raw")}))))'),0))
    put('val',when(name+'cancel',1,0,ref('raw')))
    # Literal CSS numbers are range-clamped by some engines before calc().
    # Build the threshold inside the math expression instead of writing 1e100.
    put('big',f'--int(max(0,sign(abs({ref("val")}) - pow(10,100) * .9999999999995)))')
    put('invalid',when(name+'negative',-1,ref('fraction'),0))
    put('error',when(prior_error,'ok',choose(name+'invalid',{1:'power'},
        when(name+'powerr',1,'zero',when(name+'divzero',1,'zero',when(name+'big',1,'range','ok')))),v(prior_error)))


def math_wiring(c):
    p = c.put
    p('unit',when('mode','rad','1rad','1deg'))
    start = len(c.rules)
    p('percentBase',choose('op',dict.fromkeys(['plus','minus'],'calc(var(--subtotal))'),1))
    unary(c,'post','key',v('x'))
    c.branch(start,[*ALT,'recip','neg','pct'])
    p('preError','ok')
    reduce(c,'cur','',v('x'),'preError')
    # Pop the innermost frame on ')'. '=' folds the remaining frames too.
    start = len(c.rules)
    for field,default in [('left','0 +'),('power','off'),('fn','group'),('text','""'),('op','start'),('subtotal',0),('mult',1)]:
        p('outer'+field,choose('depth',{i+1:v(f'{field}{i}') for i in range(DEPTH)},default))
    unary(c,'close','outerfn',v('curval'))
    p('closeError',when('curerror','ok',v('closeerror'),v('curerror')))
    c.branch(start,['close'])
    value, error = 'curval', 'curerror'
    for i in range(DEPTH):
        p(f'fold{i}active',f'--int(max(0,sign(var(--depth) - {i})))')
    start = len(c.rules)
    for i in reversed(range(DEPTH)):
        name = f'fold{i}'
        unary(c,name+'u',f'fn{i}',v(value))
        normalize(c,name+'arg',f'calc({v(name+"uval")} * {v(f"mult{i}")})')
        p(name+'prior',when(error,'ok',v(name+'uerror'),v(error)))
        reduce(c,name,i,v(name+'arg'),name+'prior')
        p(name+'result',when(name+'active',1,v(name+'val'),v(value)))
        p(name+'status',when(name+'active',1,v(name+'error'),v(error)))
        value,error = name+'result',name+'status'
    p('eval',v(value))
    p('evalError',v(error))
    c.branch(start,['equals'])


ALT = {'sin':'asin','cos':'acos','tan':'atan','log':'ten','square':'cube',
       'sqrt':'cbrt','power':'fact','pi':'e','ln':'exp'}
FUNCTIONS = {'sin':'sin','cos':'cos','tan':'tan','asin':'sin⁻¹','acos':'cos⁻¹',
             'atan':'tan⁻¹','sqrt':'√','cbrt':'∛','ln':'ln','log':'log','ten':'10^','exp':'e^'}
SYMBOLS = {'plus':'+', 'minus':'−', 'mul':'×', 'div':'÷', 'power':'^'}
NOTICES = {'zero':'除数不能为零','root':'负数没有实数平方根','angle':'该角度的正切无定义',
           'inverse':'输入须在 −1 到 1 之间','logarithm':'对数的真数必须大于零',
           'power':'负底数需要整数指数','factorial':'阶乘仅支持 0 到 69 的整数',
           'range':'超出显示范围','missing':'请先输入数值','deep':f'最多嵌套 {DEPTH} 层括号',
           'extra':'没有待闭合的括号','digits':'最多输入 12 位','noMem':'存储器为空'}


def actions(c):
    p = c.put
    p('key',when('shift',1,choose('button',ALT,v('button')),v('button')))
    p('kind',choose('key',{
        **dict.fromkeys(map(str,range(10)),'digit'), **dict.fromkeys(FUNCTIONS,'function'),
        **dict.fromkeys(SYMBOLS,'binary'), **dict.fromkeys(['pi','e','ans','mr',*[f'h{i}' for i in range(HISTORY)]],'constant'),
        **dict.fromkeys(('square','cube','fact','recip','pct'),'unary')},v('key')))
    # Changing the pending operator reuses the snapshot before that operator.
    p('replace',when('kind','binary',when('zpart','empty',
        when('zpower','off',when('zop','start',0,1),1),0),0))
    p('empty',choose('part',{'empty':1,'sign':1},0))
    p('new',choose('part',{'answer':1,'value':1,'empty':1,'sign':1},0))
    p('hasdot',when('frac',-1,0,1))
    p('leading',when('size',1,when('frac',-1,when('rawzero',0,1,0),0),0))
    p('rawzero','--int(sign(var(--raw)))')
    p('implicit',choose('kind',{'constant':choose('part',{'num':1,'value':1},0),
        'open':choose('part',{'num':1,'value':1},0),'digit':when('part','value',1,0),
        'dot':when('part','value',1,0)},0))
    p('trim',when('part','num',when('frac',0,1,when('size',1,0,1)),0))
    p('constant',choose('key',{'pi':'calc(pi)','e':'calc(e)','mr':v('mem'),'ans':v('ans'),
        **{f'h{i}':v(f'hval{i}') for i in range(HISTORY)}},0))
    p('intent',choose('kind',{
        'digit':when('new',1,'type',when('size',12,'digits','type')),
        'dot':when('new',1,'type',when('hasdot',1,'idle','type')),
        'del':when('trim',1,'erase','undo'),
        'constant':when('key','mr',when('stored',0,'noMem','load'),'load'),
        'function':when('empty',1,'open','apply'),
        'neg':when('empty',1,'sign',when('part','num','flip','apply')),
        'unary':when('empty',1,'missing','apply'),
        'binary':when('empty',1,when('key','minus','sign','missing'),when('key','power','raise','push')),
        'close':when('depth',0,'extra',when('empty',1,'missing','close')),
        'equals':when('empty',1,'missing',when('part','answer','idle','equals')),
        'mplus':when('empty',1,'missing','store'),'mminus':when('empty',1,'missing','store')},v('kind')))
    p('saved',when('stored',1,v('mem'),0))
    p('memoryResult',when('key','mplus','calc(var(--saved) + var(--x))','calc(var(--saved) - var(--x))'))
    p('candidate',choose('intent',{'apply':v('postval'),'equals':v('eval'),'close':'calc(var(--closeval) * var(--outermult))',
        'store':v('memoryResult'),'load':'calc(var(--polarity) * var(--constant))'},0))
    p('overflow','--int(max(0,sign(abs(var(--packedexp)) - 99)))')
    p('fault',choose('intent',{'open':when('depth',DEPTH,'deep','ok'),
        'close':v('closeError'),'apply':v('posterror'),'equals':v('evalError'),
        'raise':v('curerror'),'push':v('curerror'),**{s:s for s in NOTICES}},when('implicit',1,v('curerror'),'ok')))
    p('issue',when('fault','ok',when('overflow',1,'range','ok'),v('fault')))
    p('action',when('issue','ok',v('intent'),'error'))
    p('msg',choose('issue',{k:f'"{val}"' for k,val in NOTICES.items()},'""'))
    p('pushUndo',choose('action',{'type':v('new'),**dict.fromkeys(('push','apply','close','open','load','sign','raise','equals'),1)},0))
    p('polarity',when('part','sign',-1,1))
    p('full',' '.join([when(f'fold{i}active',1,v(f'text{i}'),'""') for i in range(DEPTH)]+[v('text'),v('lex')]))
    p('closed',v('full')+' '+choose('depth',{i:f'"{")"*i}"' for i in range(1,DEPTH+1)},'""'))
    p('inline','var(--text) var(--lex)')
    p('label',when('part','sign','"−"','""')+' '+choose('key',{k:f'"{s}("' for k,s in FUNCTIONS.items()},'"("'))
    p('mark',choose('key',{k:f'" {s} "' for k,s in SYMBOLS.items()},'""'))
    p('operator',choose('key',{'plus':'+','minus':'-','mul':'*','div':'/'},'+'))
    p('wrapped',choose('key',{'neg':'"−(" var(--lex) ")"','square':'"(" var(--lex) ")²"',
        'cube':'"(" var(--lex) ")³"','fact':'var(--lex) "!"','pct':'var(--lex) "%"',
        'recip':'"1/(" var(--lex) ")"'},'var(--label) var(--lex) ")"'))
    p('startText',when('implicit',1,'var(--inline) " × "',v('text')))
    p('startLeft',when('implicit',1,'var(--cursequence) *',v('left')))
    p('startPower',when('implicit',1,'off',v('power')))
    p('startOp',when('implicit',1,'mul',v('op')))
    p('startSubtotal',when('implicit',1,v('curval'),v('subtotal')))


def registers(c):
    p = c.put
    def remember(k,initial):
        for i in range(UNDO):
            slot=f'u{i}'+k
            saved = v(f'u{i-1}'+k) if i else v(k)
            older = v(f'u{i+1}'+k) if i+1 < UNDO else initial
            push = when('replace',1,v(slot),when('pushUndo',1,saved,v(slot)))
            c.reg(slot,initial,choose('action',{'ac':initial,'undo':older},push))

    def state(k, initial, **changes):
        # A short undo stack records structural edits; DEL on a number uses
        # integer arithmetic, so individual digits never consume undo slots.
        p(k,when('replace',1,v('u0'+k),v('z'+k)))
        c.reg('z'+k,initial,choose('action',{'ac':initial,'undo':v('u0'+k),**changes},v(k)))
        p('n'+k,v('nz'+k))
        remember(k,initial)

    def frame(k,initial,start):
        # Only '(' can overwrite a stack slot. Journal that one slot, not
        # every frame, in each undo checkpoint. Closing never erases it.
        p('saved'+k,choose('depth',{i:v(f'{k}{i}') for i in range(DEPTH)},initial))
        remember('saved'+k,initial)
        for i in range(DEPTH):
            slot=f'{k}{i}'
            c.reg(slot,initial,choose('action',{'ac':initial,
                'open':when('depth',i,start,v(slot)),
                'undo':when('u0depth',i,v('u0saved'+k),v(slot))},v(slot)))

    c.reg('mode','deg',when('action','mode',when('mode','deg','rad','deg'),v('mode')))
    c.reg('shift',0,when('action','shift',when('shift',1,0,1),0))
    c.reg('panel','pad',choose('action',{'history':when('panel','history','pad','history'),
        'clearHistory':'history','help':when('panel','help','pad','help')},'pad'))
    c.reg('mem',0,choose('action',{'mc':0,'store':v('packed')},v('mem')))
    c.reg('stored',0,choose('action',{'mc':0,'store':1},v('stored')))
    c.reg('ans',0,when('action','equals',v('packed'),v('ans')))
    c.reg('last','""',when('action','equals','var(--closed) " ="',v('last')))
    for i in range(HISTORY):
        for key,initial,new in [('hval',0,v('packed')),('htext','""',v('closed')),
                                 ('hres','""',v('showtext')),('hused',0,1)]:
            k = f'{key}{i}'
            c.reg(k,initial,choose('action',{'clearHistory':initial,'equals':v(f'{key}{i-1}') if i else new},v(k)))

    p('input',when('kind','dot',0,v('key')))
    p('appending',when('new',1,0,when('kind','dot',0,when('leading',1,0,1))))
    state('size',0,type=when('new',1,1,'--int(calc(var(--size) + var(--appending)))'),
          erase=when('frac',0,v('size'),'--int(calc(var(--size) - 1))'))
    state('frac',-1,type=when('kind','dot',0,when('new',1,-1,when('frac',-1,-1,'--int(calc(var(--frac) + 1))'))),
          erase=when('frac',-1,-1,'--int(calc(var(--frac) - 1))'))
    p('appendRaw',when('new',1,v('input'),when('kind','dot',v('raw'),
          when('leading',1,v('input'),'calc(var(--raw) * 10 + var(--input))'))))
    p('updatedRaw',choose('action',{'type':v('appendRaw'),
        'erase':when('frac',0,v('raw'),'round(down,var(--raw) / 10)')},0))
    p('rawPair','calc(--int(round(down,var(--updatedRaw) / 1e6)) * 1e6 + --int(mod(var(--updatedRaw),1e6)))')
    state('raw',0,type=v('rawPair'),erase=v('rawPair'))
    state('minus',0,type=when('new',1,when('part','sign',1,0),v('minus')),
          flip='--int(calc(1 - var(--minus)))')
    p('typed','calc((1 - 2 * var(--nminus)) * var(--nraw) / pow(10,max(0,var(--nfrac))))')
    p('decimal','--int(calc(var(--nsize) - var(--nfrac)))')
    parts=[when('nminus',1,'"−"','""')]
    for j in range(1,13):
        p(f'hidden{j}',f'--int(max(0,sign({j} - var(--nsize))))')
        digit = quotient(v('nraw'), f'pow(10,var(--nsize) - {j})')
        p(f'input{j}',f'--int(mod({digit},10))')
        parts.append(when(f'hidden{j}',1,'""',f'--digit(var(--input{j})) '+when('decimal',j,'"."','""')))
    p('inputText',' '.join(parts))
    p('opposite',when('part','sign','empty','sign'))
    state('part','empty',type='num',load='value',apply='value',open='empty',close='value',
          push='empty',**{'raise':'empty'},sign=v('opposite'),equals='answer')
    state('x',0,type=v('typed'),flip=v('typed'),erase=v('typed'),sign=0,open=0,
          close=v('packed'),apply=v('packed'),load=v('packed'),equals=v('packed'))
    state('lex','""',type=v('inputText'),erase=v('inputText'),flip=v('inputText'),
          sign=when('part','sign','""','"−"'),open='""',close='var(--inline) ")"',
          apply=v('wrapped'),push='""',**{'raise':'""'},equals=v('showtext'),
          load=when('part','sign','"−"','""')+' '+choose('key',{'pi':'"π"','e':'"e"','ans':'"Ans"','mr':'"MR"'},v('showtext')))
    state('depth',0,open='--int(calc(var(--depth) + 1))',close='--int(calc(var(--depth) - 1))',equals=0)
    fields = [('left','0 +','var(--cursequence) var(--operator)',v('left')),
              ('power','off','off',v('curfactor')),('op','start',v('key'),v('op')),
              ('subtotal',0,v('curval'),v('subtotal')),
              ('text','""','var(--inline) var(--mark)','var(--inline) " ^ "')]
    for k,init,push,power in fields:
        start = v('start'+k.capitalize())
        state(k,init,type=start,load=start,push=push,**{'raise':power},equals=init,
              open=v('label') if k=='text' else init,close=v('outer'+k))
        frame(k,init,start)
    frame('fn','group',v('key'))
    frame('mult',1,v('polarity'))


def engine(tape):
    c=Circuit()
    actions(c)
    math_wiring(c)
    normalize(c,'packed',v('candidate'))
    registers(c)
    format_number(c,'show',v('nx'))
    c.put('line',when('npart','answer',v('nlast'),' '.join([
        when(f'nextlevel{i}',1,v(f'ntext{i}'),'""') for i in range(DEPTH)]+[v('ntext'),v('nlex')])))
    for i in range(DEPTH):
        c.put(f'nextlevel{i}',f'--int(max(0,sign(var(--ndepth) - {i})))')
    c.put('ghost',choose('ndepth',{i:f'"{")"*i}"' for i in range(1,DEPTH+1)},'""'))
    return c.emit(tape)


SCI = [('shift','2nd'),('sin','sin'),('cos','cos'),('tan','tan'),('log','log'),
       ('square','x²'),('sqrt','√'),('power','xʸ'),('pi','π'),('ln','ln'),
       ('open','('),('close',')'),('recip','1/x'),('pct','%'),('neg','±')]
SECOND = dict(zip(ALT,('sin⁻¹','cos⁻¹','tan⁻¹','10ˣ','x³','∛','x!','e','eˣ')))
MAIN = [('7','7'),('8','8'),('9','9'),('del','DEL'),('ac','AC'),
        ('4','4'),('5','5'),('6','6'),('mul','×'),('div','÷'),
        ('1','1'),('2','2'),('3','3'),('plus','+'),('minus','−'),
        ('0','0'),('dot','.'),('ans','Ans'),('equals','=')]
ROW = [('mode','角度制切换'),('mc','MC'),('mr','MR'),('mminus','M−'),('mplus','M+'),('history','历史记录')]
NAMES = {'del':'退格 / 撤销','ac':'清除当前算式','shift':'切换第二功能','mc':'清除存储',
         'mminus':'从存储中减去当前数值','mplus':'将当前数值加到存储','mr':'读取存储',
         'ans':'上次结果','neg':'切换正负','recip':'倒数','power':'乘方 / 阶乘','pct':'百分比',
         'open':'左括号','close':'右括号','equals':'计算结果','dot':'小数点'}


def power_rules():
    # The last tick still has a readout, but no label to accept another key.
    # Use the same cursor for the key, battery and switch; no separate timer.
    for used in range(STEPS + 1):
        left = STEPS - used
        percent = (100 * left + STEPS // 2) // STEPS
        bars = (4 * left + STEPS - 1) // STEPS
        power = 'empty' if not left else 'low' if bars == 1 else 'on'
        key = f'.key .l{used}{{display:block}}' if left else ''
        yield (f'@container style(--cursor:{used}){{{key}'
               f'.engine{{--percent:"{percent}%";--bars:{bars};--power:{power}}}}}')


def controls(tape):
    css=['.machine{--button:idle;--bank:c}',
         '@function --digit(--d <integer>) returns <string>{result:'+
         choose('d',{i:f'"{i}"' for i in range(10)},'""')+'}']
    keys = []
    if tape:
        css += ['.machine{--cursor:0;--ready:if(style(--button:idle):--i0(calc(1 + 1));else:0)}',
                '@container style(--ready:2){.warning{display:none}}',
                '.key label{display:none;position:absolute;inset:-3px -2px -5px;z-index:2;cursor:pointer;touch-action:manipulation}',
                *power_rules()]
    else:
        for active,nxt in zip('abc','bca'):
            css += [f'.machine:has(.{active}:checked){{--bank:{active}}}',
                    f'@container style(--bank:{active}){{.key .{nxt}{{display:block}}}}']
    def button(key, title, body=None):
        name=escape(NAMES.get(key,title),quote=True)
        if tape:
            j = len(keys)
            keys.append(key)
            css.append(f'.slot:has(>.b{j}:checked) + .port{{--button:{key}}}')
            inputs = ''.join(f'<label class=l{i} for=p{i}k{j} aria-label="{name}"></label>' for i in range(STEPS))
        else:
            css.append(f'.machine:has(.k-{key} :checked){{--button:{key}}}')
            inputs=''.join(f'<input class="{s}" type="radio" name="press" aria-label="{name}" autocomplete="off">' for s in 'abc')
        if body is None:
            body=f'<span>{title}</span>'
            if key in SECOND:
                body+=f'<em>{SECOND[key]}</em>'
        return f'<div class="key k-{key}" data-key="{key}" title="{name}">{inputs}<div class="cap">{body}</div></div>'
    row={'mode':'<span>DEG</span><span>RAD</span>','history':'<i aria-hidden="true"></i>'}
    blocks={'ROW':'\n'.join(button(k,t,row.get(k)) for k,t in ROW),
            'SCI':'\n'.join(button(*item) for item in SCI),
            'MAIN':'\n'.join(button(*item) for item in MAIN),
            'HELP':button('help','使用说明','<b>?</b> 使用说明'),
            'EXIT':button('exit','关闭','×'),'CLEAR':button('clearHistory','清空记录'),
            'HISTORY':'\n'.join(button(f'h{i}',f'使用第 {i+1} 条结果','<span></span><strong></strong>') for i in range(HISTORY))}
    for i in range(HISTORY):
        css += [f'.k-h{i} span:after{{content:var(--nhtext{i})}}.k-h{i} strong:after{{content:var(--nhres{i})}}',
                f'@container style(--nhused{i}:0){{.k-h{i}{{display:none}}}}']
    if tape:
        # One hidden radio group per step. A label on each visible key
        # selects that key in the next free group, even on repeated taps.
        start = ['<div class=tick>']
        for i in range(STEPS):
            start.append('<div hidden class=slot>')
            start.extend(f'<input type=radio name=p{i} class=b{j} id=p{i}k{j}>' for j in range(len(keys)))
            start.append(f'</div><div class=port style="--next:{i+1}"><div class=tick>\n')
        blocks['START'] = ''.join(start)
        blocks['END'] = '</div>' * (2*STEPS + 1)
        # Shutting down hides the LCD and locks the keypad. The other side of
        # the switch uses native form reset to clear every radio and turn on.
        blocks['POWER'] = '''
      <div class="power">
        <input class="shutdown" type="checkbox" role="switch" checked autocomplete="off"
               aria-label="电源，关机后重新开机会清空所有状态" title="关机（重新开机将全部复位）">
        <button class="reset" type="reset" aria-label="开机并全部复位" title="开机并复位，清空输入、设置、记忆和历史"></button>
        <i class="power-icon" aria-hidden="true"></i>
        <div class="switch" aria-hidden="true"><b>ON</b><b>OFF</b><i></i></div>
      </div>'''
        blocks['BATTERY'] = '''
          <div class="charge" title="剩余电量，每按一次键消耗一份电量">
            <b class="power-alert" role="status"></b><b class="percent"></b>
            <div class="battery" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
          </div>'''
        blocks['FOOT'] = '<span class="power-hint" role="status">关机再开机可复位</span>'
        blocks['POWER_GUIDE'] = (f'<p><b>电源</b>　满电可按 {STEPS} 次，AC、DEL 和面板操作也会耗电。'
                                 '关机后再开机将清空算式、历史、Ans 和存储器，恢复 DEG 和满电。'
                                 '电量耗尽会保留最后的显示，按右上角开关即可复位。</p>')
        blocks['BROWSER'] = ''
    else:
        blocks.update(START='', END='', FOOT='<span class="tag">PURE CSS</span>',
                      POWER='', POWER_GUIDE='', BROWSER='请使用新版 Edge / Chrome。',
                      BATTERY='<div class="battery" aria-hidden="true"><i></i><i></i><i></i></div>')
    return blocks, '\n'.join(css)


def lcd():
    # Cells count from the right. Both entry and result use exactly the same
    # lit segments; typed decimals retain trailing zeroes and the radix point.
    rules=['.readout{',
        '  --typing:'+when('npart','num',1,0)+';',
        '  --lastDigit:'+when('typing',1,'--int(calc(var(--nsize) - 1))',v('showend'))+';',
        '  --radix:'+when('typing',1,v('nfrac'),when('showend',v('showpoint'),-1,'--int(calc(var(--showend) - var(--showpoint)))'))+';',
        '  --negative:'+when('typing',1,v('nminus'),when('npart','sign',1,when('showsign',-1,1,0)))+';',
        '  --scientific:'+when('typing',1,0,v('showsci'))+';',
        '  --spoken:'+when('typing',1,v('inputText'),when('npart','sign','"−0"',v('showtext')))+';',
        '}', '.cell{',
        '  --digitIndex:--int(calc(var(--lastDigit) - var(--slot)));',
        '  --value:'+when('typing',1,choose('digitIndex',{i:v(f'input{i+1}') for i in range(12)},'blank'),
                         choose('digitIndex',{i:v(f'showd{i}') for i in range(12)},'blank'))+';',
        '  --punct:'+when('radix',v('slot'),1,0)+';',
        '}']
    for seg,nums in zip('abcdefg',('02356789','01234789','013456789','0235689','0268','045689','2345689')):
        rules.append('@container '+' or '.join(f'style(--value:{d})' for d in nums)+f'{{.cell .seg-{seg}{{opacity:1}}}}')
    segments = ''.join(f'<i class="seg-{s}"></i>' for s in 'abcdefg')+'<i class="point"></i>'
    cells = ''.join(f'<div class="cell" style="--slot:{i}">{segments}</div>' for i in reversed(range(12)))
    funcs=[]
    def leaf(m):
        name=f'--lcd{len(funcs)}'
        funcs.append(f'@function {name}(--x <integer>) returns <integer>{{result:var(--x)}}')
        return name+'('
    css=re.sub(r'--int\(',leaf,'\n'.join(rules))
    return cells,'\n'.join(funcs)+css


def build(tape=False):
    page=(HERE/'surface.html').read_text(encoding='utf-8')
    blocks,keys=controls(tape)
    dest = OUT
    if tape:
        dest = OUT.with_name('VECTOR-WebKit.html')
        page = page.replace('<main class="machine"', '<form autocomplete="off" class="machine"').replace('</main>', '</form>')
        page = page.replace('请用新版 Chrome 或 Edge 打开。', '请使用支持这些功能的浏览器，如 Safari 27.3+ 或新版 Chrome / Edge。')
        page = page.replace('</style>', (HERE/'power.css').read_text(encoding='utf-8') + '</style>')
        page = page.replace('VECTOR SC-12 · 纯 CSS', 'VECTOR SC-12 · WebKit 实验版 · 纯 CSS')
    blocks['CELLS'],digits=lcd()
    for k,body in blocks.items():
        assert page.count(f'<!--{k}-->') == 1
        page=page.replace(f'<!--{k}-->',body)
    page=page.replace('/*CIRCUIT*/','\n'.join([engine(tape),keys,digits]))
    assert '<script' not in page.lower() and 'script-src \'none\'' in page
    dest.write_bytes(page.encode('utf-8'))
    print(dest.name,dest.stat().st_size,'bytes')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--webkit', action='store_true', help='Build a bounded, animation-free key log instead of Blink registers')
    build(parser.parse_args().webkit)
