"""
Builds assets/glossary.txt from WordNet 3.0 (the Debian/Ubuntu package 'wordnet-base'):

    python tools/build_glossary.py /usr/share/wordnet

A word counts for a field only when its usual meaning belongs there, so 'osmosis' and 'basalt' are
study words, 'arthritis' is a medical one, and 'table' or 'set' are neither.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

DOMAINS = {
    "Education": """chemistry computer_science biology physics botany mathematics statistics genetics linguistics anatomy psychology geology
        grammar astronomy zoology physiology logic philosophy electronics economics geometry biochemistry arithmetic cosmology optics
        phonetics prosody ecology anthropology archeology rhetoric meteorology thermodynamics trigonometry algebra calculus microbiology
        neuroscience electricity literature poetry psychoanalysis sociology Greek_mythology Roman_mythology telecommunication""",
    "Medical": "medicine pathology psychiatry surgery dentistry obstetrics pharmacology immunology ophthalmology",
}
# Everything below these meanings (word, a word that must be in the definition)
ROOTS = {
    "Education": [("discipline", "branch of knowledge"), ("chemical_element", ""), ("compound", "chemistry"), ("elementary_particle", ""),
                  ("rock", "aggregate of minerals"), ("mineral", "solid homogeneous"), ("geological_time", ""), ("chemical_process", ""),
                  ("natural_phenomenon", ""), ("equation", "mathematical statement"), ("mathematical_relation", ""),
                  ("theorem", "proved"), ("figure", "two-dimensional"), ("polyhedron", ""), ("cell", "structural and functional unit"),
                  ("organelle", ""), ("macromolecule", ""), ("philosophical_doctrine", ""), ("scientific_theory", ""),
                  ("grammatical_category", ""), ("part_of_speech", ""), ("rhetorical_device", ""), ("theorem", ""), ("algorithm", ""),
                  ("philosopher", ""), ("mathematician", ""), ("physicist", ""), ("chemist", "scientist"), ("biologist", ""),
                  ("poet", ""), ("dramatist", ""), ("emperor", ""), ("astronomer", ""), ("economist", ""), ("war", "armed conflict"),
                  ("battle", "hostile meeting"), ("dynasty", ""), ("revolution", "overthrow"), ("taxonomic_group", ""), ("vector", "variable quantity"),
                  ("physical_property", ""), ("tissue", "organism"), ("biological_process", ""), ("syllogism", ""), ("semiconductor_device", ""), ("pigment", "plant and animal"), ("vitamin", ""),
                  ("igneous_rock", ""), ("fictional_character", ""), ("programming_language", ""), ("number_system", ""), ("synthesis", "process of producing a chemical"), ("flux", ""), ("ethic", "")],
    "Medical": [("disease", ""), ("symptom", ""), ("medicine", "treat"), ("medical_procedure", ""), ("injury", "physical damage"),
                ("medical_instrument", ""), ("surgeon", ""), ("specialist", "medicine"), ("inflammation", ""), ("vaccine", ""),
                ("mental_disorder", ""), ("deficiency_disease", ""), ("infection", "pathological"), ("bone", "rigid connective")],
}
EVERYDAY = set("""weight speed time color colour size light heat sound power rain snow wind storm cloud weather water oil salt sugar gold silver iron
    paper glass square circle line point angle cross star sun moon current charge interest work force temperature strength balance
    account name number word sentence noise fire cold cough headache fever rest cut burn plaster iron tin lead copper steel wine will may march
    bill burns pope gray green brown young bell wolfe west stone price jordan hill hunt ford rose lily growth increase development change
    turn answer question message reply report letter address street road house home bed door table chair age date year month day week hour minute
    law order rule contract agreement policy party member person people group class course school education teaching engineering technology
    business management accounting marketing design science art music history architecture nursing medicine diamond pearl rock coal gas
    visibility quality color appearance smell taste texture hardness length width height density volume pressure stress strain heartache
    attack shock stroke break wound pill tablet capsule aid treatment operation bandage check test complex block unit press
    credit deposit return drive ram bus boot driver port host server client user login password file folder window menu application program
    computer software internet website email mail post network data information record document page copy print hello welcome received annual growing vintage two one yearly
    veterinary monthly chocolate cocoa cooking baking ceremony celebration festival temple church marriage wedding birthday family friend mother father
    baby child children woman women kitchen garden gardening plant flower tree fruit vegetable animal insect bird fish horse cattle
    phone mobile camera battery charger screen button remote machine cleaning detergent conclusion introduction summary contents index
    abstract appendix delivery package product service customer purchase order invoice receipt insurance policy claim""".split())


NEVER = [("food", ""), ("time_period", ""), ("beverage", ""), ("garment", ""), ("dog", "genus Canis")]  # and what is below these
# Terms of school and college subjects that WordNet lacks or files under something else.
MORE = {"Education": """
    entropy,enthalpy,flux,gauss law,coulomb,faraday,ampere,maxwell,ohm law,kirchhoff,thevenin,norton theorem,newton,bernoulli,reynolds number,
    young modulus,hooke law,doppler effect,photoelectric,relativity,quantum,heisenberg,schrodinger,semiconductor,diode,transistor,mosfet,op amp,
    electrostatics,electromagnetic,electromagnetism,projectile,centripetal,torque,momentum,kinetic energy,potential energy,optics,refraction,
    reversible process,irreversible,second law,carnot,rankine cycle,otto cycle,first law,adiabatic,isothermal,simple harmonic,
    photosynthesis,chlorophyll,mitosis,meiosis,chromosome,ribosome,mitochondria,transpiration,respiration,mendel,natural selection,ecosystem,
    food chain,fat soluble,water soluble,hormone,enzyme,nervous system,digestive system,circulatory system,plant kingdom,taxonomy,
    periodic table,valency,covalent,ionic bond,electronegativity,molarity,titration,stoichiometry,redox,electrolysis,benzene,alkane,alkene,isomer,
    le chatelier,catalyst,polymer,hybridization,oxidation state,haloalkane,aldehyde,ketone,
    trigonometry,pythagoras,quadratic,polynomial,logarithm,permutation,combinatorics,probability,bayes,laplace transform,fourier,taylor series,
    eigenvalue,eigenvector,determinant,differentiation,integration,differential equation,limits and continuity,set theory,venn diagram,
    arithmetic progression,geometric progression,number theory,graph theory,linear programming,standard deviation,regression,binomial,poisson,
    normal distribution,hypothesis testing,null hypothesis,coordinate geometry,parabola,ellipse,hyperbola,mensuration,surface area,
    declension,conjugation,sandhi,samasa,sanskrit,figure of speech,figures of speech,active voice,passive voice,reported speech,tenses,preposition,
    character sketch,soliloquy,sonnet,stanza,rhyme scheme,macbeth,hamlet,othello,julius caesar,merchant of venice,romeo and juliet,wordsworth,
    keats,shakespeare,robert frost,tagore,comprehension passage,precis,letter writing,essay writing,
    kant,aristotle,plato,socrates,descartes,nietzsche,utilitarianism,categorical imperative,deontology,metaphysics,epistemology,existentialism,
    freud,piaget,maslow,pavlov,classical conditioning,operant conditioning,cognitive,behaviourism,vygotsky,
    durkheim,weber,karl marx,capitalism,socialism,feudalism,mercantilism,industrial revolution,french revolution,russian revolution,world war,
    cold war,treaty of versailles,mughal,maurya,gupta empire,chola,indus valley,harappa,mohenjo daro,quit india,non cooperation,civil disobedience,
    freedom struggle,sepoy mutiny,partition of bengal,preamble,fundamental rights,directive principles,lok sabha,rajya sabha,judicial review,
    plate tectonics,erosion,weathering,monsoon,latitude,longitude,tropic of cancer,igneous,metamorphic,sedimentary,soil profile,river basin,
    demand curve,supply curve,indifference curve,gdp,fiscal policy,monetary policy,monopoly,oligopoly,perfect competition,national income,
    price elasticity,marginal cost,marginal costing,break even,contribution margin,pv ratio,journal entries,trial balance,ledger posting,
    depreciation,working capital management,capital budgeting,ratio analysis,consideration,offer and acceptance,law of torts,tort,ipc,crpc,
    indian contract act,indian penal code,constitutional law,mens rea,res judicata,locus standi,
    engineering graphics,engineering drawing,orthographic projection,isometric,first angle projection,projection of points,projection of lines,
    bending moment,shear force,shear stress,strain gauge,truss,concrete mix,slump test,water cement ratio,surveying,theodolite,
    heat exchanger,boundary layer,turbine,venturimeter,gear train,cam and follower,crystal structure,iron carbon,phase diagram,welding,lathe,
    kinematics,jacobian,denavit hartenberg,dh parameters,transfer function,root locus,bode plot,nyquist,pid controller,laplace,
    amplitude modulation,frequency modulation,qpsk,nyquist rate,sampling theorem,z transform,fft,impulse response,convolution,antenna,
    transmission line,smith chart,induction motor,synchronous,transformer,alternator,power factor,rectifier,inverter circuit,
    linked list,binary tree,binary search,hash table,hashing,recursion,quicksort,merge sort,dijkstra,dynamic programming,greedy,big o,
    time complexity,space complexity,stack frame,endianness,big endian,little endian,program counter,cache,paging,segmentation,deadlock,semaphore,
    mutex,round robin,context switch,page replacement,normalization,er diagram,relational algebra,foreign key,primary key,b tree,serializability,
    osi model,subnet,subnetting,tcp ip,routing protocol,three way handshake,checksum,crc,hamming code,parity bit,flip flop,multiplexer,
    k map,karnaugh,boolean algebra,logic gates,half adder,full adder,finite automata,dfa,nfa,regular expression,context free,turing machine,
    pumping lemma,lexical analysis,parser,compiler,polymorphism,inheritance,encapsulation,abstraction,constructor,lambda calculus,haskell,
    lazy evaluation,foldr,list comprehension,git clone,git commit,git branch,git merge,git rebase,docker,kubernetes,html,css,javascript,
    neural network,backpropagation,gradient descent,perceptron,overfitting,decision tree,random forest,support vector,k means,clustering,
    precision and recall,confusion matrix,attention mechanism,transformer model,word embedding,reinforcement learning,blockchain,cryptography,
    rsa,diffie hellman,public key,sha 256,buffer overflow,sql injection,qubit,hadamard,cnot,superposition,
    segmentation targeting positioning,marketing mix,swot,porter,five forces,hawthorne,motivation theory,herzberg,theory x,
    raga,tala,carnatic,impressionism,cubism,renaissance,baroque,gothic,vastu,bharatanatyam,natya shastra
    """, "Medical": """
    low back pain,knee pain,physiotherapy exercises,blood sugar,blood glucose,hba1c,lipid profile,thyroid function,liver function,kidney function,
    ecg,x ray,ct scan,sonography,paracetamol,ibuprofen,amoxicillin,azithromycin,metformin,omeprazole,cetirizine,insulin dose,vaccination,immunization
    """}


def main(folder: Path) -> None:
    synsets: dict[tuple[str, str], tuple[list[str], list, str]] = {}
    for pos, name in (("n", "noun"), ("v", "verb"), ("a", "adj"), ("r", "adv")):
        for line in (folder / f"data.{name}").read_text(encoding="latin-1").splitlines():
            if line.startswith(" "):
                continue
            head, _, gloss = line.partition(" | ")
            part = head.split()
            count = int(part[3], 16)
            words = [re.sub(r"\(\w+\)$", "", part[4 + 2 * i]) for i in range(count)]
            at = 4 + 2 * count
            links = [(part[at + 1 + 4 * i], (part[at + 3 + 4 * i], part[at + 2 + 4 * i])) for i in range(int(part[at]))]
            synsets[pos, part[0]] = words, [(s, ("a" if p == "s" else p, o)) for s, (p, o) in links], gloss
    below = defaultdict(list)
    for key, (_, links, _) in synsets.items():
        for symbol, other in links:
            if symbol in ("@", "@i"):
                below[other].append(key)
    field: dict[tuple[str, str], str] = {}
    for area, names in DOMAINS.items():
        wanted = set(names.split())
        for key, (_, links, _) in synsets.items():
            if any(s == ";c" and wanted & set(synsets[o][0]) for s, o in links):
                field.setdefault(key, area)
    for area in ("Medical", "Education"):
        for word, clue in ROOTS[area]:
            todo = [k for k, (words, _, gloss) in synsets.items() if k[0] == "n" and word in words and clue in gloss]
            while todo:
                key = todo.pop()
                if key not in field:
                    field[key] = area
                    todo += below[key]
    for key, (_, links, _) in list(synsets.items()):  # 'igneous' pertains to a rock, 'reversible' to nothing
        near = [field[o] for s, o in links if s == "\\" and o in field]
        if key not in field and near:
            field[key] = near[0]
    for word, clue in NEVER:
        todo = [k for k, (words, _, gloss) in synsets.items() if k[0] == "n" and word in words and clue in gloss]
        while todo:
            key = todo.pop()
            if field.get(key) != "":
                field[key] = ""
                todo += below[key]
    uses: dict[str, list[tuple[int, str | None]]] = defaultdict(list)
    for pos, name in (("n", "noun"), ("v", "verb"), ("a", "adj"), ("r", "adv")):
        for line in (folder / f"index.{name}").read_text(encoding="latin-1").splitlines():
            if line.startswith(" "):
                continue
            part = line.split()
            at = 4 + int(part[3])
            tagged, offsets = int(part[at + 1]), part[at + 2:]
            for i, offset in enumerate(offsets):  # the most frequent meaning comes first
                uses[part[0]].append(((2 if i < tagged else 0) + (1 if i == 0 else 0), field.get((pos, offset))))
    found = defaultdict(set)
    for word, meanings in uses.items():
        plain = re.sub(r"[-_']", " ", word)
        if len(word) < 5 or not re.fullmatch(r"[a-z ]+", plain) or plain in EVERYDAY or len(plain.split()) > 3:
            continue
        for area in ROOTS:
            inside = sum(w for w, a in meanings if a == area) + sum(a == area for _, a in meanings)
            outside = sum(w for w, a in meanings if a != area) + sum(a != area for _, a in meanings)
            if inside > outside:
                found[area].add(plain)
    for area, words in MORE.items():
        for word in (w.strip() for w in words.replace("\n", " ").split(",")):
            for other in found.values():
                other.discard(word)
            found[area].add(re.sub(r"\s+", " ", word))
    out = ["# Words by field, derived from WordNet 3.0. Copyright 2006 by Princeton University. All rights reserved.",
           "# Licence: see THIRD_PARTY_NOTICES.md. Made by tools/build_glossary.py"]
    out += [f"{area}: " + ",".join(sorted(words)) for area, words in sorted(found.items())]
    target = Path(__file__).resolve().parent.parent / "assets" / "glossary.txt"
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    print({a: len(w) for a, w in found.items()}, target.stat().st_size)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
