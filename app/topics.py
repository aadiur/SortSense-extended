"""
SortSense deterministic topic engine (offline, no LLM).

Scores extracted text against a general subject taxonomy using weighted,
word-boundary term matches. Evidence is counted per *distinct* term so a
repeated word cannot inflate confidence. Headings and filenames add
corroboration. The result carries the matched terms so the UI can show why.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from app.naming import is_generic_filename

# subject -> {term: weight}. Weight 3 = near-unique to the subject, 2 = strong, 1 = supporting.
_LEXICON: dict[str, dict[str, int]] = {
    "DBMS": {
        "dbms": 3, "database management system": 3, "database management systems": 3,
        "normalization": 2, "normalisation": 2, "1nf": 3, "2nf": 3, "3nf": 3, "bcnf": 3,
        "functional dependency": 3, "functional dependencies": 3, "candidate key": 2,
        "primary key": 2, "foreign key": 2, "sql": 2, "join": 1, "inner join": 2, "left join": 2,
        "acid": 2, "transaction": 1, "transactions": 1, "commit": 1, "rollback": 2, "savepoint": 2,
        "er diagram": 3, "entity relationship": 3, "relational": 1, "relation": 1, "schema": 1,
        "database": 2, "databases": 2, "query": 1, "select": 1, "index": 1, "concurrency control": 2,
        "transitive dependency": 3, "partial dependency": 3, "super key": 3, "relational algebra": 3,
        "relational model": 3, "two phase locking": 3, "serializability": 3, "mongodb": 3, "nosql": 3, "b+ tree": 3,
        "stored procedure": 3, "decompose": 2, "tuple": 2, "attributes": 2, "joins": 2, "trigger": 2, "triggers": 2,
    },
    "DSA": {
        "dsa": 3, "data structure": 3, "data structures": 3, "algorithm": 2, "algorithms": 2,
        "binary search tree": 3, "bst": 3, "linked list": 3, "stack": 1, "queue": 1,
        "breadth first search": 3, "depth first search": 3, "bfs": 3, "dfs": 3,
        "merge sort": 3, "quick sort": 3, "heap sort": 3, "sorting": 1, "time complexity": 3,
        "space complexity": 3, "big o": 2, "adjacency list": 3, "adjacency matrix": 2,
        "dijkstra": 3, "dynamic programming": 3, "recursion": 1, "hash table": 3,
        "binary search": 2, "inorder traversal": 2, "subtree": 1, "pivot": 1, "heap": 1,
        "avl": 3, "avl tree": 3, "avl trees": 3, "red black tree": 3, "b-tree": 3, "b tree": 3, "balance factor": 3,
        "linear probing": 3, "collision resolution": 3, "priority queue": 3, "circular queue": 3, "bubble sort": 3,
        "insertion sort": 3, "selection sort": 3, "asymptotic notation": 3, "greedy algorithm": 3,
        "divide and conquer": 3, "knapsack": 3, "minimum spanning tree": 3, "kruskal": 3, "prim's algorithm": 3,
        "bellman ford": 3, "floyd warshall": 3, "backtracking": 3, "n queens": 3, "preorder": 3, "postorder": 3,
        "traversal": 2, "rotation": 2, "hashing": 2, "worst case": 2, "recurrence": 2, "node": 1, "nodes": 1,
    },
    "OOPS": {
        "oops": 3, "oop": 3, "object oriented": 3, "object-oriented": 3, "inheritance": 3,
        "polymorphism": 3, "encapsulation": 3, "abstraction": 2, "abstract class": 3,
        "interface": 1, "method overriding": 3, "overloading": 2, "constructor": 2,
        "class": 1, "object": 1, "objects": 1, "access modifier": 3, "access modifiers": 3,
        "private": 1, "protected": 1, "public": 1, "java": 1, "data hiding": 3, "instance": 1,
    },
    "Discrete Mathematics": {
        "discrete mathematics": 3, "discrete math": 3, "propositional logic": 3, "proposition": 2,
        "truth table": 3, "logical connectives": 3, "biconditional": 3, "implication": 2,
        "set theory": 3, "relations": 1, "reflexive": 3, "symmetric": 2, "antisymmetric": 3,
        "transitive": 2, "partial order": 3, "partial orders": 3, "cartesian product": 3,
        "graph theory": 3, "vertices": 1, "edges": 1, "spanning tree": 2, "spanning trees": 2,
        "combinatorics": 3, "permutation": 2, "combination": 1, "pigeonhole": 3, "induction": 2,
        "cycles": 1, "connectedness": 2, "acyclic": 2, "predicate logic": 3, "boolean algebra": 2,
    },
    "Operating Systems": {
        "operating system": 3, "operating systems": 3, "process scheduling": 3, "deadlock": 3,
        "semaphore": 3, "mutex": 3, "paging": 3, "virtual memory": 3, "context switch": 3,
        "kernel": 2, "thread": 1, "threads": 1, "cpu scheduling": 3, "round robin": 2,
        "page replacement": 3, "file system": 1, "inode": 3, "race condition": 2,
        "producer consumer": 3, "critical section": 3, "dining philosophers": 3, "bankers algorithm": 3,
        "banker's algorithm": 3, "system call": 3, "system calls": 3, "process control block": 3, "page table": 3,
        "page fault": 3, "thrashing": 3, "belady": 3, "shortest job first": 3, "fcfs": 3, "memory management": 3,
        "fork": 3, "interprocess communication": 3, "disk scheduling": 3, "semaphores": 2,
        "process synchronization": 2, "preemptive": 2, "starvation": 2, "segmentation": 2, "burst time": 2,
    },
    "Computer Networks": {
        "computer network": 3, "computer networks": 3, "tcp": 3, "udp": 3, "ip address": 3,
        "osi model": 3, "routing": 2, "subnet": 3, "dns": 3, "http": 2, "ethernet": 3,
        "router": 2, "packet": 2, "bandwidth": 2, "latency": 1, "protocol": 1, "firewall": 2,
        "subnetting": 3, "subnet mask": 3, "cidr": 3, "broadcast address": 3, "network layer": 3, "transport layer": 3,
        "data link layer": 3, "mac address": 3, "three way handshake": 3, "sliding window": 3, "ospf": 3, "bgp": 3,
        "distance vector": 3, "link state": 3, "ipv4": 3, "ipv6": 3, "csma": 3, "go back n": 3, "selective repeat": 3,
        "congestion control": 3, "broadcast": 2, "topology": 2, "network id": 2, "socket": 2, "sockets": 2, "nat": 2,
        "arp": 2, "dhcp": 2, "switching": 2, "hosts": 1,
    },
    "Machine Learning": {
        "machine learning": 3, "neural network": 3, "neural networks": 3, "gradient descent": 3,
        "overfitting": 3, "regression": 2, "classification": 1, "training set": 3,
        "supervised learning": 3, "unsupervised learning": 3, "backpropagation": 3,
        "random forest": 3, "decision tree": 2, "feature": 1, "loss function": 3, "clustering": 2,
        "convolutional neural network": 3, "cnn": 3, "rnn": 3, "lstm": 3, "transformer model": 3, "max pooling": 3,
        "relu": 3, "softmax": 3, "sigmoid": 3, "logistic regression": 3, "linear regression": 3,
        "support vector machine": 3, "svm": 3, "k means": 3, "k-means": 3, "knn": 3, "pca": 3,
        "principal component analysis": 3, "confusion matrix": 3, "cross validation": 3, "bias variance": 3,
        "naive bayes": 3, "reinforcement learning": 3, "deep learning": 3, "dropout": 3, "perceptron": 3,
        "feature extraction": 3, "convolution": 2, "stride": 2, "padding": 2, "epoch": 2, "epochs": 2,
        "hyperparameters": 2, "precision and recall": 2, "fully connected layer": 2, "layer": 1,
    },
    "NLP": {
        "nlp": 3, "natural language processing": 3, "tokenization": 3, "tokenisation": 3,
        "named entity": 3, "part of speech": 3, "language model": 2, "word embedding": 3,
        "sentiment analysis": 3, "stemming": 2, "lemmatization": 3, "corpus": 2,
        "latent dirichlet allocation": 3, "topic modeling": 3, "dirichlet": 3, "bag of words": 3, "tf-idf": 3,
        "n-gram": 3, "word2vec": 3, "machine translation": 3, "pos tagging": 3, "perplexity": 3, "gibbs sampling": 3,
        "embedding": 2, "embeddings": 2,
    },
    "Python": {"python": 3, "pandas": 3, "numpy": 3, "list comprehension": 3, "pip install": 3, "def ": 1,
               "python program": 3, "program": 1},
    "C Programming": {
        "c programming": 3, "cprogramming": 3, "c program": 3, "printf": 3, "scanf": 3, "stdio h": 3, "stdio.h": 3, "pointers": 2,
        "pointer": 1, "malloc": 3, "int main": 2, "structures and unions": 3,
    },
    "Digital Electronics": {
        "digital electronics": 3, "digital systems": 3, "logic gates": 3, "flip flop": 3, "flip-flop": 3, "flip flops": 3,
        "karnaugh map": 3, "k-map": 3, "combinational circuits": 3, "sequential circuits": 3, "multiplexer": 3,
        "decoder": 2, "full adder": 3, "half adder": 3, "logic expression": 2, "boolean algebra": 2, "binary number": 2,
        "k map": 3, "jk flip flop": 3, "d flip flop": 3, "shift register": 3, "ripple counter": 3, "truth tables": 3,
        "sr latch": 3, "demultiplexer": 3, "encoder": 3, "vhdl": 3, "verilog": 3, "mealy": 3, "moore machine": 3,
        "2's complement": 3, "gray code": 3, "nand": 2, "nor gate": 2, "xor": 2, "counters": 2, "minterms": 2,
        "maxterms": 2, "logic": 1,
    },
    "Electrical Engineering": {
        "electrical engineering": 3, "electronics engineering": 2, "kirchhoff": 3, "thevenin": 3, "norton": 2, "op-amp": 3,
        "transistor": 3, "transistors": 3, "diode": 3, "resistor": 2, "capacitor": 2, "ac circuits": 3, "voltage": 2,
        "transformer": 1, "inductor": 2, "rectifier": 3,
        "bjt": 3, "mosfet": 3, "jfet": 3, "common emitter": 3, "pn junction": 3, "p-n junction": 3, "zener": 3,
        "op amp": 3, "operational amplifier": 3, "induction motor": 3, "synchronous motor": 3, "dc motor": 3,
        "phasor": 3, "power factor": 3, "three phase": 3, "threshold voltage": 3, "mesh analysis": 3,
        "nodal analysis": 3, "superposition theorem": 3, "breadboard": 3, "uart": 3, "i2c": 3, "arduino": 3,
        "microcontrollers": 3, "raspberry pi": 3, "pwm": 3, "adc": 3, "collector": 2, "emitter": 2, "amplifier": 2,
        "saturation region": 2, "drain": 2, "baud rate": 2, "spi": 2, "sensor": 2, "actuator": 2, "stator": 2,
        "rotor": 2, "circuit": 2, "current": 1, "serial communication": 1,
    },
    "Optimization": {
        "optimization techniques": 3, "optimisation": 2, "optimization": 2, "linear programming": 3, "simplex method": 3,
        "golden section": 3, "bracketing": 2, "steepest descent": 3, "lagrange multiplier": 3, "lagrange multipliers": 3,
        "kkt": 3, "newton's method": 2, "optimality criteria": 3,
    },
    "Computer Architecture": {
        "computer architecture": 3, "computer organization": 3, "instruction set": 3, "pipelining": 3, "cache memory": 3,
        "risc-v": 3, "mips": 2, "assembly language": 3, "microprocessor": 3, "addressing modes": 3,
        "arm architecture": 3, "arm processor": 3, "legv8": 3, "armv8": 3, "ldur": 3, "stur": 3, "ldr": 3, "cbz": 3,
        "cbnz": 3, "lsl": 3, "lsr": 3, "opcode": 3, "datapath": 3, "data path": 3, "alu": 3, "program counter": 3,
        "instruction format": 3, "instruction formats": 3, "instruction cycle": 3, "machine language": 3,
        "machine code": 3, "register file": 3, "control hazard": 3, "data hazard": 3, "structural hazard": 3,
        "branch prediction": 3, "pipelined": 3, "memory hierarchy": 3, "cache miss": 3, "cache hit": 3,
        "direct mapped": 3, "set associative": 3, "booth's algorithm": 3, "booth algorithm": 3, "ieee 754": 3,
        "floating point": 3, "risc": 3, "cisc": 3, "8086": 3, "8085": 3, "microcontroller": 3, "interrupt handling": 3,
        "cpi": 3, "amdahl's law": 3, "regwrite": 3, "memread": 3, "assembler": 2, "mnemonic": 2, "operand": 2,
        "operands": 2, "registers": 2, "hazard": 2, "hazards": 2, "forwarding": 2, "cache": 2, "microarchitecture": 2,
        "mantissa": 2, "program execution": 2, "shift left": 2, "shift right": 2, "load register": 2,
        "store register": 2, "offset": 2, "loop unrolling": 2, "register": 1, "instruction": 1, "instructions": 1,
        "memory address": 1, "branch": 1, "stall": 1, "processor": 1, "cpu": 1,
    },
    "Theory of Computation": {
        "theory of computation": 3, "formal languages": 3, "finite automata": 3, "turing machine": 3, "context free grammar": 3,
        "regular expression": 2, "pushdown automata": 3, "compiler design": 3,
        "pumping lemma": 3, "regular language": 3, "regular languages": 3, "context free": 3, "dfa": 3, "nfa": 3,
        "epsilon closure": 3, "chomsky normal form": 3, "halting problem": 3, "undecidable": 3, "lexical analysis": 3,
        "parse tree": 3, "syntax analysis": 3, "three address code": 3, "first and follow": 3, "grammar": 2,
        "regular expressions": 2, "automaton": 2, "ll(1)": 2,
    },
    "Software Engineering": {
        "software engineering": 3, "software development life cycle": 3, "sdlc": 3, "waterfall model": 3, "use case diagram": 3,
        "uml": 2, "agile": 1, "software testing": 3,
        "design patterns": 3, "singleton": 3, "black box testing": 3, "white box testing": 3, "scrum": 3,
        "class diagram": 3, "sequence diagram": 3, "srs document": 3, "cohesion": 3, "cyclomatic complexity": 3,
        "devops": 3, "coupling": 2, "unit testing": 2, "spiral model": 2,
    },
    "Biology": {
        "biology": 3, "bacteria": 2, "photosynthesis": 3, "dna": 2, "protein": 2, "enzyme": 2, "chromosome": 3, "genetics": 3,
        "organism": 2,
        "mitosis": 3, "meiosis": 3, "prophase": 3, "metaphase": 3, "anaphase": 3, "telophase": 3, "ribosome": 3,
        "mitochondria": 3, "cell division": 3, "natural selection": 3, "ecosystem": 3, "rna": 3, "transcription": 3,
        "human digestive system": 3, "nervous system": 3, "cell membrane": 3, "biotechnology": 3, "microbiology": 3,
        "anatomy": 3, "physiology": 3, "taxonomy": 3, "mendel": 3, "species": 2, "evolution": 2, "hormone": 2,
        "hormones": 2, "cell": 2, "neuron": 2, "tissue": 2,
    },
    "Economics": {
        "economics": 3, "microeconomics": 3, "macroeconomics": 3, "supply and demand": 3, "inflation": 2, "gdp": 2,
        "elasticity": 2,
        "demand curve": 3, "marginal utility": 3, "indifference curve": 3, "monopoly": 3, "oligopoly": 3,
        "opportunity cost": 3, "fiscal policy": 3, "monetary policy": 3, "market equilibrium": 3,
        "price elasticity": 3, "national income": 3, "supply curve": 2, "equilibrium": 2, "marginal cost": 2,
    },
    "Mathematics": {
        "calculus": 3, "linear algebra": 3, "matrix": 2, "matrices": 2, "eigenvalue": 3,
        "derivative": 2, "integral": 2, "differential equation": 3, "differential equations": 3, "probability": 2,
        "statistics": 2, "theorem": 1, "mathematics": 2, "limit": 1, "limits": 1, "functions of several variables": 3,
        "several variables": 3, "partial derivative": 3, "partial derivatives": 3, "partial differentiation": 3,
        "multiple integrals": 3, "double integral": 3, "vector calculus": 3, "vector space": 3, "eigenvalues": 3,
        "eigenvector": 3, "linear transformation": 3, "laplace transform": 3, "fourier series": 3, "maxima and minima": 3,
        "continuity": 1, "differentiation": 2, "integration": 1, "determinant": 2, "random variable": 3,
        "bayes theorem": 3, "bayes' theorem": 3, "taylor series": 3, "maclaurin": 3, "chinese remainder theorem": 3,
        "modular inverse": 3, "modular arithmetic": 3, "fermat's little theorem": 3, "euler's theorem": 3,
        "z transform": 3, "z-transform": 3, "region of convergence": 3, "fourier transform": 3, "half range": 3,
        "binomial distribution": 3, "poisson distribution": 3, "normal distribution": 3, "hypothesis testing": 3,
        "conditional probability": 3, "newton raphson": 3, "runge kutta": 3, "trapezoidal rule": 3,
        "simpson's rule": 3, "gauss elimination": 3, "cayley hamilton": 3, "green's theorem": 3, "stokes theorem": 3,
        "rank of a matrix": 3, "gradient divergence and curl": 3, "trigonometry": 3, "quadratic equation": 3,
        "number theory": 3, "standard deviation": 3, "prior": 2, "posterior": 2, "odd functions": 2,
        "even functions": 2, "partial fractions": 2, "remainder": 2, "polynomial": 2, "variance": 2, "geometry": 2,
        "algebra": 2, "arithmetic progression": 2, "logarithm": 2, "congruence": 2, "expand": 1, "proof": 1,
        "lemma": 1,
    },
    "Physics": {
        "physics": 3, "quantum": 3, "electrodynamics": 3, "thermodynamics": 3, "velocity": 2,
        "momentum": 2, "newton": 2, "electric field": 3, "magnetic field": 3, "wavelength": 2,
        "carnot": 3, "photoelectric effect": 3, "schrodinger": 3, "schrodinger equation": 3, "wave function": 3,
        "interference": 3, "diffraction": 3, "laser": 3, "lasers": 3, "semiconductors": 3, "ohm's law": 3,
        "newton's laws": 3, "projectile motion": 3, "simple harmonic motion": 3, "optics": 3, "maxwell's equations": 3,
        "relativity": 3, "superconductivity": 3, "doppler": 3, "adiabatic": 2, "isothermal": 2, "entropy": 2,
        "kinetic energy": 2, "friction": 2, "acceleration": 2, "refraction": 2, "polarization": 2, "force": 1,
        "energy": 1,
    },
    "Chemistry": {
        "chemistry": 3, "organic chemistry": 3, "molecule": 2, "molecules": 2, "periodic table": 3,
        "reaction": 1, "covalent": 3, "ionic bond": 3, "stoichiometry": 3, "acid": 1, "electron": 1,
        "sn1": 3, "sn2": 3, "nucleophile": 3, "carbocation": 3, "electrophile": 3, "titration": 3, "molarity": 3,
        "alkane": 3, "alkene": 3, "benzene": 3, "redox": 3, "electrolysis": 3, "le chatelier": 3, "hybridization": 3,
        "isomerism": 3, "polymerization": 3, "ph scale": 3, "atomic structure": 3, "chemical bonding": 3,
        "corrosion": 3, "buffer solution": 3, "catalyst": 2, "oxidation": 2, "reagent": 2, "polymer": 2, "polymers": 2,
        "equilibrium constant": 2, "moles": 2, "valence": 2,
    },
    "Mechanical Engineering": {
        "mechanical engineering": 3, "strength of materials": 3, "fluid mechanics": 3, "bernoulli": 3,
        "reynolds number": 3, "heat transfer": 3, "carnot cycle": 3, "otto cycle": 3, "diesel cycle": 3,
        "rankine cycle": 3, "free body diagram": 3, "bending moment": 3, "shear force": 3, "stress and strain": 3,
        "machine design": 3, "ic engine": 3, "theory of machines": 3, "gear train": 3, "lathe": 3,
        "milling machine": 3, "cad cam": 3, "autocad": 3, "moment of inertia": 3, "laminar": 3, "turbulent flow": 3,
        "welding": 2, "casting": 2, "turbine": 2, "viscosity": 2, "torque": 2, "refrigeration": 2, "heat exchanger": 2,
        "machining": 2,
    },
    "Civil Engineering": {
        "civil engineering": 3, "truss": 3, "method of joints": 3, "method of sections": 3, "surveying": 3,
        "soil mechanics": 3, "reinforced concrete": 3, "structural analysis": 3, "geotechnical": 3,
        "highway engineering": 3, "environmental engineering": 3, "water treatment": 3, "theodolite": 3,
        "building materials": 3, "rcc": 3, "concrete": 2, "beam": 2, "beams": 2, "column design": 2,
        "foundation design": 2, "cement": 2, "aggregate": 2,
    },
    "Signals and Systems": {
        "signals and systems": 3, "digital signal processing": 3, "dsp": 3, "lti system": 3, "impulse response": 3,
        "nyquist": 3, "sampling theorem": 3, "amplitude modulation": 3, "frequency modulation": 3, "fir filter": 3,
        "iir filter": 3, "transfer function": 3, "bode plot": 3, "root locus": 3, "control systems": 3, "antenna": 3,
        "modulation": 2, "demodulation": 2, "poles and zeros": 2, "discrete time": 2, "aliasing": 2, "noise figure": 2,
    },
    "Cyber Security": {
        "cryptography": 3, "cyber security": 3, "cybersecurity": 3, "network security": 3, "information security": 3,
        "rsa": 3, "public key": 3, "private key": 3, "diffie hellman": 3, "aes": 3, "des algorithm": 3, "sha-256": 3,
        "digital signature": 3, "symmetric key": 3, "asymmetric key": 3, "sql injection": 3, "cross site scripting": 3,
        "block cipher": 3, "caesar cipher": 3, "elliptic curve": 3, "encryption": 2, "decryption": 2, "encrypt": 2,
        "decrypt": 2, "cipher": 2, "hash function": 2, "phishing": 2, "malware": 2, "plaintext": 2, "attack": 1,
        "key": 1,
    },
    "Web Development": {
        "web development": 3, "jsp": 3, "servlet": 3, "servlets": 3, "html and css": 3, "javascript": 3, "react js": 3,
        "reactjs": 3, "node js": 3, "nodejs": 3, "express js": 3, "rest api": 3, "dom manipulation": 3,
        "spring boot": 3, "django": 3, "ajax": 3, "html": 2, "css": 2, "servlet container": 2, "frontend": 2,
        "backend": 2, "flexbox": 2, "bootstrap": 2,
    },
    "Cloud Computing": {
        "cloud computing": 3, "virtualization": 3, "hypervisor": 3, "iaas": 3, "paas": 3, "saas": 3, "docker": 3,
        "kubernetes": 3, "hadoop": 3, "mapreduce": 3, "hdfs": 3, "distributed systems": 3, "big data": 3,
        "apache spark": 3, "internet of things": 3, "iot": 3, "mqtt": 3, "blockchain": 3, "containers": 2,
        "scalability": 2, "load balancer": 2, "edge computing": 2,
    },
    "Artificial Intelligence": {
        "artificial intelligence": 3, "heuristic search": 3, "minimax": 3, "alpha beta pruning": 3, "expert system": 3,
        "knowledge representation": 3, "first order logic": 3, "constraint satisfaction": 3, "best first search": 3,
        "uninformed search": 3, "fuzzy logic": 3, "genetic algorithm": 3, "intelligent agent": 2, "agents": 2,
        "heuristic": 2, "state space": 2,
    },
    "Management": {
        "swot": 3, "swot analysis": 3, "porter five forces": 3, "porter's five forces": 3, "marketing mix": 3,
        "4ps of marketing": 3, "maslow": 3, "organizational behaviour": 3, "organizational behavior": 3,
        "principles of management": 3, "henri fayol": 3, "human resource management": 3, "operations management": 3,
        "consumer behaviour": 3, "financial accounting": 3, "cost accounting": 3, "break even analysis": 3,
        "working capital management": 3, "trial balance": 3, "journal entries": 3, "business ethics": 3,
        "entrepreneurship development": 3, "strengths": 2, "weaknesses": 2, "segmentation": 2, "case study": 2,
        "motivation theories": 2, "leadership styles": 2, "opportunities": 1, "threats": 1,
    },
}

_COMPILED: dict[str, list[tuple[str, int, re.Pattern[str]]]] = {
    subj: [
        (term, w, re.compile(r"(?<![a-z0-9])" + re.escape(term.strip()) + r"(?![a-z0-9])", re.I))
        for term, w in terms.items()
    ]
    for subj, terms in _LEXICON.items()
}

_TITLE_LINE_RE = re.compile(r"^\s*(?:topic|title|chapter|unit|module|lesson|subject|sub|course|notification|circular)\s*[:\-–]\s*(.+?)\s*$", re.I)


@dataclass(frozen=True)
class TopicResult:
    subject: str | None
    confidence: float          # evidence-based, 0..0.92
    matched_terms: list[str] = field(default_factory=list)
    runner_up: str | None = None
    score: float = 0.0
    reasons: list[str] = field(default_factory=list)


def _lines(text: str) -> list[str]:
    """Lines without the bullet in front ('\u2022', '-', or the 'o' Word uses)."""
    stripped = (re.sub(r"^\s*(?:[\u2022\u25cf\u25aa\u25e6*\u2013-]|o(?=\s+[A-Z]))\s+", "", ln).strip() for ln in text.splitlines())
    return [ln for ln in stripped if ln]


def classify_topic(text: str, filename: str = "") -> TopicResult:
    """Return the best subject for *text*, or subject=None when evidence is too thin."""
    body = text[:8000]
    head = " \n".join(_lines(body)[:3])
    fname = re.sub(r"[_\-.]+", " ", filename)
    scores: dict[str, float] = {}
    hits: dict[str, list[str]] = {}
    head_hits: dict[str, int] = {}
    for subj, entries in _COMPILED.items():
        total = 0.0
        for term, w, pat in entries:
            in_body = bool(pat.search(body))
            in_head = bool(pat.search(head))
            in_name = bool(pat.search(fname))
            if not (in_body or in_head or in_name):
                continue
            total += w + (1.5 * w if in_head else 0) + (0.5 * w if in_name else 0)
            hits.setdefault(subj, []).append(term.strip())
            if in_head and w >= 2:
                head_hits[subj] = head_hits.get(subj, 0) + 1
        if total:
            scores[subj] = total
    if not scores:
        return TopicResult(None, 0.0)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best, top = ranked[0]
    second_name, second = ranked[1] if len(ranked) > 1 else (None, 0.0)
    distinct = len(hits[best])
    strong = sum(1 for t in hits[best] if any(t == tt.strip() and w >= 2 for tt, w, _ in _COMPILED[best]))
    if distinct < 2 or strong < 1:
        # A slide or two about 'LSL' has no second term. It is enough when it is what the file is about.
        term = hits[best][0]
        special = _LEXICON[best].get(term, 0) == 3
        if special and head_hits.get(best) and top >= 1.5 * second and len(body) < 1500:
            return TopicResult(best, 0.52, hits[best], second_name, top, [f"Is about {term} ({best})"])
        return TopicResult(None, 0.0, hits[best], best, top)
    margin = (top - second) / top if top else 0.0
    strength = min(1.0, top / 18.0)
    conf = 0.30 + 0.38 * strength + 0.22 * margin + (0.04 if head_hits.get(best) else 0.0)
    if margin < 0.15:
        conf = min(conf, 0.60)  # genuinely ambiguous between two subjects
    conf = round(min(0.92, conf), 2)
    reasons = [f"Matched {distinct} {best} terms: " + ", ".join(hits[best][:6])]
    if head_hits.get(best):
        reasons.append("Subject terms appear in the document heading")
    if second_name and second:
        reasons.append(f"Next closest subject: {second_name}")
    return TopicResult(best, conf, hits[best], second_name, top, reasons)


# Loose single-mention subject hints, used only for documents already known to be academic.
_SUBJECT_HINTS: list[tuple[str, str]] = [
    ("Python", r"python"), ("NLP", r"nlp|natural language processing"), ("Operating Systems", r"operating systems?|os"),
    ("Machine Learning", r"machine learning|ml"), ("Artificial Intelligence", r"artificial intelligence|ai"),
    ("DBMS", r"databases?|dbms|sql"), ("Computer Networks", r"computer networks?|networking"),
    ("DSA", r"data structures?|algorithms?|dsa"), ("OOPS", r"oops?|object[ -]oriented"),
    ("Discrete Mathematics", r"discrete math(?:ematics|s)?"),
    ("C Programming", r"c ?programming"), ("Digital Electronics", r"digital (?:electronics|systems|design|logic)"),
    ("Optimization", r"optimi[sz]ation"), ("Electrical Engineering", r"electrical(?: and electronics)?(?: engineering)?"),
    ("Computer Architecture", r"computer (?:architecture|organi[sz]ation)"), ("Theory of Computation", r"theory of computation|automata"),
    ("Software Engineering", r"software engineering"), ("Biology", r"biology"), ("Economics", r"economics"),
    ("Mathematics", r"mathematics|calculus|linear algebra|maths?|probability|differential equations?|functions of several variables"),
    ("Physics", r"physics|electrodynamics|quantum"), ("Chemistry", r"chemistry"),
    ("Mechanical Engineering", r"mechanical engineering|fluid mechanics|thermal engineering"), ("Civil Engineering", r"civil engineering"),
    ("Signals and Systems", r"signals and systems|signal processing"), ("Cyber Security", r"cryptography|cyber ?security"),
    ("Web Development", r"web development|web technolog(?:y|ies)"), ("Cloud Computing", r"cloud computing"),
]
_HINTS = [(name, re.compile(rf"(?<![a-z0-9])(?:{pat})(?![a-z0-9])", re.I)) for name, pat in _SUBJECT_HINTS]

# Every name a subject goes by, for matching folders and instructions.
SUBJECT_ALIASES: dict[str, tuple[str, ...]] = {
    "DBMS": ("dbms", "database", "databases", "database management systems", "database systems", "sql"),
    "DSA": ("dsa", "data structures", "algorithms", "data structures and algorithms"),
    "OOPS": ("oops", "oop", "object oriented programming"),
    "Discrete Mathematics": ("discrete mathematics", "discrete maths", "discrete math", "discrete structures"),
    "Operating Systems": ("operating systems", "os"),
    "Computer Networks": ("computer networks", "networking", "cn"),
    "Machine Learning": ("machine learning", "ml"),
    "Artificial Intelligence": ("artificial intelligence", "ai"),
    "NLP": ("nlp", "natural language processing"),
    "Python": ("python", "python programming"),
    "Mathematics": ("mathematics", "maths", "math"),
    "Physics": ("physics",), "Chemistry": ("chemistry",),
    "C Programming": ("c programming", "cprogramming", "c language", "c programs"),
    "Digital Electronics": ("digital electronics", "digital systems", "digital logic", "digital design"),
    "Electrical Engineering": ("electrical engineering", "electrical", "eee"),
    "Optimization": ("optimization", "optimisation", "optimization techniques"),
    "Computer Architecture": ("computer architecture", "computer organization", "coa"),
    "Theory of Computation": ("theory of computation", "toc", "automata"),
    "Software Engineering": ("software engineering",), "Biology": ("biology",), "Economics": ("economics",),
    "Mechanical Engineering": ("mechanical engineering", "mechanical", "mech"), "Civil Engineering": ("civil engineering", "civil"),
    "Signals and Systems": ("signals and systems", "signals", "dsp", "digital signal processing"),
    "Cyber Security": ("cyber security", "cryptography", "network security"), "Web Development": ("web development", "web technologies"),
    "Cloud Computing": ("cloud computing", "cloud", "iot", "internet of things"), "Management": ("management", "mba"),
}


def detect_subject(text: str) -> str | None:
    """First subject named in *text* (underscores count as spaces)."""
    text = text.replace("_", " ")
    return next((name for name, pat in _HINTS if pat.search(text)), None)


# Lines that open many documents but never describe them.
_NOT_A_TITLE = re.compile(
    r"^(?:(?:he|she|they|it|this|i|we|you|there)\s+\w+\s|(?:his|her|our|my)\s+\w+\s+(?:is|was|are|were|has|had)\b|dear|with love|love|to|from|date|dated|page|ref|reference|confidential|draft|name|roll|phone|tel|email|e-mail|address|"
    r"www|https?|cc|sir|madam|hi|hello|hey|thank\w*|regards|yours|sincerely|(?:patient|applicant|candidate|employee|customer|student)(?:'s)?\s*(?:name|id|no|code|:)|"
    r"register|registration|account|booking id|order id|age|dob|signed|submitted)\b", re.I)


def _is_title(line: str) -> bool:
    if not 3 <= len(line) <= 80 or line.endswith((".", ",", ";", "?", "!")) or _NOT_A_TITLE.match(line) or re.match(r"\d\s+\d", line):
        return False
    if "@" in line or "://" in line or len(line.split()) > 12:
        return False
    letters = sum(ch.isalpha() for ch in line)
    return letters >= 3 and letters >= 0.5 * len(line.replace(" ", ""))


_DOCUMENT_NOUN = re.compile(
    r"\b(?:report|letter|(?:application|registration|claim|consent|admission|order|request|nomination|entry|feedback) form|certificate|policy|statement|guide|order|plan|application|description|review|specification|handbook|"
    r"worksheet|key|notice|appraisal|manual|advice|receipt|bill|will|horoscope|syllabus|schedule|proposal|(?:cheat|fact|balance|answer|data|time|formula|attendance|marks?|tip|reference|salary)\s?sheet|card|summary|"
    r"complaint|pass|challan|memo|chart|extract|passbook|notes|checklist|profile|manual|instructions|deed|licen[cs]e|permit|declaration|survey|checklist|itinerary|record)\s*(?:$|\d|\bof\b|\bfor\b)", re.I)
_SENDER_LINE = re.compile(r"\b(?:ltd|limited|llp|inc|corporation|bank|university|college|institute|hospital|government|ministry|"
                          r"department|board|commission|private|foundation|school|clinic|diagnostics)\b", re.I)


def is_sender_line(line: str) -> bool:
    """'Zomato Limited' says who, not what."""
    return bool(_SENDER_LINE.search(line.replace("_", " "))) and not _DOCUMENT_NOUN.search(line.replace("_", " "))


def suggest_title(text: str, subject: str | None = None, sender: str | None = None, slides: bool = False) -> str | None:
    """Pick a concise human title from the document content (no filename hardcoding)."""
    lines = _lines(text[:3000])
    if slides and lines and _is_title(lines[0]) and not is_generic_filename(lines[0]):
        return clean_title(lines[0])  # the first slide says it
    for i, ln in enumerate(lines[:4]):  # 'Weekly Status Report' rather than the company printed above it
        if _is_title(ln) and _DOCUMENT_NOUN.search(ln) and ":" not in ln and len(ln.split()) <= 8:
            above = lines[i - 1] if i else ""
            if len(ln.split()) <= 2 and above and ":" not in above and _is_title(above) and len(above.split()) <= 6:
                return clean_title(f"{above} {ln}")  # 'Operating Instructions' of what
            if re.match(r"an? ", ln, re.I) and above and ":" not in above and _is_title(above) and not _SENDER_LINE.search(above):
                return clean_title(above)  # 'A Handbook of ...' is the subtitle
            if not is_generic_filename(ln):
                return clean_title(ln)
            if sender:
                return clean_title(f"{sender} {ln}")  # 'Final Bill' alone says too little
    for ln in lines[:15]:
        m = _TITLE_LINE_RE.match(ln)
        if m and (title := clean_title(m.group(1))) and re.search(r"[^\W\d_]{2}", title):
            return title
    for ln in lines[:8]:
        md = re.match(r"^#{1,3}\s+(.+)$", ln)
        if md and (title := clean_title(md.group(1))):
            return title
    for ln in lines[:8]:
        if _is_title(ln) and re.search(
                r"\b(circular|notification|examination paper|question paper|lecture notes|study material|"
                r"agreement|certificate|minutes of|board meeting)\b", ln, re.I):
            return clean_title(ln)
    for ln in sorted(lines[:3], key=lambda ln: (bool(_SENDER_LINE.search(ln)), ":" in ln and ln != lines[0])):
        if _is_title(ln) and not is_generic_filename(ln):  # "Notes" alone is no better than the old name
            return clean_title(ln)
    return None


_SMALL_WORDS = {"and", "or", "of", "the", "in", "to", "a", "an", "for", "with", "on", "by"}
_ACRONYMS = {"BST", "BFS", "DFS", "SQL", "ACID", "DBMS", "DSA", "OOP", "OOPS", "NLP", "TCP", "UDP", "ER", "OS", "AI",
             "ML", "IT", "1NF", "2NF", "3NF"}


def clean_title(raw: str) -> str | None:
    """'DBMS LAB - SQL JOINS' -> 'DBMS_Lab_SQL_Joins'. Keeps non-Latin scripts and mixed-case names intact."""
    raw = re.sub(r"[`*_#>]+", " ", raw)
    # \w excludes combining vowel signs (Hindi, Tamil...), so test the Unicode category instead
    raw = "".join(ch if ch.isalnum() or ch in "&+-" or unicodedata.category(ch)[0] == "M" else " " for ch in raw)
    words = [w for w in raw.split() if w.strip("-&+")][:8]
    if not words:
        return None
    shouting = raw.isupper() and not (len(words) == 1 and len(words[0]) <= 6)  # 'LDUR' is a name, not a shout
    out = []
    for i, w in enumerate(words):
        if w.upper() in _ACRONYMS and w.isupper():
            out.append(w)
        elif w.lower() in _SMALL_WORDS and i:
            out.append(w.lower())
        elif w[0].isdigit():
            out.append(w.upper())
        else:
            out.append(w.capitalize() if shouting else w[0].upper() + w[1:])
    return "_".join(out)[:60].rstrip("_-") or None
