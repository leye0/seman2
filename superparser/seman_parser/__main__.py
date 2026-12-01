"""Analyze a single source paragraph, with native MRS and exact dialogue spans."""
import argparse
import json
import sys
from .engine import Parser

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ace",default="ace")
    p.add_argument("--grammar",required=True)
    p.add_argument("--text",help="One paragraph; otherwise read stdin")
    p.add_argument("--whole-only",action="store_true")
    p.add_argument("--resource-retry",action="store_true",help="Retry native zero-result RAM failures with expanded limits; retain both attempts")
    p.add_argument("--knowledge",action="store_true",help="Attach independent local lexical, POS and NER observations")
    p.add_argument("--wiktionary-word",action="append",default=[],help="Explicit online Wiktionary lookup; repeat for more words")
    p.add_argument("--wsd",action="store_true",help="Run upstream contextual WSD on content-word tokens (requires local knowledge and WSD dependencies)")
    p.add_argument("--syntax",action="store_true",help="Attach independent HanLP syntax and native reading agreement without reranking")
    p.add_argument('--srl',action='store_true',help='Attach independent neural semantic role labels')
    p.add_argument('--role-resources',metavar='DIRECTORY',help='Optional pinned VerbAtlas/SemLink local tables; requires --wsd')
    p.add_argument("--lexical-bridge",action="store_true",help="Link published WordNet entries and expressions to HanLP and native MRS source anchors")
    p.add_argument("--propbank-frames",metavar="DIRECTORY",help="Verified PropBank checkout for publisher aliases; requires --lexical-bridge")
    p.add_argument("--integrated-grammar",action="store_true",help="Expose selected source-anchored grammar with native morphology and separate lexical/ERG evidence")
    args=p.parse_args()
    if args.integrated_grammar:
        args.syntax=True
        args.lexical_bridge=True
    if args.lexical_bridge and not args.syntax: p.error("--lexical-bridge requires --syntax")
    if args.propbank_frames and not args.lexical_bridge: p.error("--propbank-frames requires --lexical-bridge")
    if args.role_resources and not args.wsd: p.error('--role-resources requires --wsd')
    text=args.text if args.text is not None else sys.stdin.read().rstrip("\r\n")
    with Parser(args.grammar,executable=args.ace) as parser:
        result=parser.parse_paragraph(text,parse_components=not args.whole_only,resource_retry=args.resource_retry)
    knowledge=None
    if args.knowledge or args.wsd:
        from .knowledge import Knowledge
        knowledge=Knowledge()
        result["external_knowledge"]=knowledge.inspect(text)
    if args.wsd:
        from .wsd import WSD
        result["wsd"]=WSD().inspect(text,result["external_knowledge"]["tokens"])
    if args.role_resources:
        from .role_resources import RoleResources
        result['role_resources']=RoleResources(args.role_resources).inspect_wsd(result['wsd'])
    if args.srl or args.syntax:
        from .srl import SRL
        provider=SRL()
        if args.srl:
            result['srl']=provider.inspect(text)
        if args.syntax:
            from .syntax import Syntax,syntax_agreement
            from .grammar_graph import project_grammar
            bridge=None
            if args.lexical_bridge:
                from .lexical_bridge import LexicalBridge
                from .propbank import PropBank
                bridge=LexicalBridge(propbank=PropBank(args.propbank_frames) if args.propbank_frames else None,knowledge=knowledge)
            units=[u for u in result["units"] if u.get("whole") is not None]
            observations=Syntax(srl=provider).inspect_many([u["source_text"] for u in units])
            morphologies=[None]*len(units)
            if args.integrated_grammar:
                from .integrated_grammar import Morphology,compose
                morphologies=list(Morphology(nlp=knowledge.nlp if knowledge else None).inspect_many(u["source_text"] for u in units))
            for unit,obs,morph in zip(units,observations,morphologies,strict=True):
                unit["external_syntax"]=obs
                try:
                    unit["grammar_graph"]=project_grammar(obs)
                except ValueError as exc:
                    unit["grammar_graph"]={"status":"invalid_provider_structure","source_sha256":obs["source_sha256"],"error":str(exc)}
                if bridge:
                    unit["lexical_bridge"]=bridge.inspect(obs,unit["whole"]["results"])
                if args.integrated_grammar:
                    readings=unit["whole"]["results"]
                    unit["integrated_grammar"]=compose(obs,morph,readings[0] if readings else None,unit["lexical_bridge"])
                unit["syntax_agreement"]=syntax_agreement(unit["whole"],obs)
    if args.wiktionary_word:
        from .knowledge import Wiktionary
        wiki=Wiktionary()
        result["wiktionary"]=[wiki.lookup(w) for w in args.wiktionary_word]
    print(json.dumps(result,ensure_ascii=False,indent=2,default=str))

if __name__=="__main__": main()
