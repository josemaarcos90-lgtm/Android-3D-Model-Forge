1	# Registro de Peças de Móveis
2	
3	Status de implementação conforme skill mansion-asset-forge.
4	
5	## Peças Concluídas
6	- [x] `mansion_nightstand` - Mesa de cabeceira (0.6m × 0.5m × 0.45m)
7	  - Gerador: `scripts/mansion_nightstand.py`
8	  - Validador: `scripts/validate_furniture.py`
9	  - Status: Implementado, CI passou ✓
10	- [x] `mansion_dresser` - Cômoda americana 80s (1.2m × 0.5m × 0.9m)
11	  - Gerador: `scripts/mansion_dresser.py`
12	  - Validador: `scripts/validate_furniture.py`
13	  - Status: Gerado, validando...
14	
15	## Peças Pendentes
16	- [ ] `mansion_wardrobe` - Guarda-roupa (2.1m × 1.2m × 0.6m)
17	- [ ] Mesa de centro
18	
19	## Especificações Técnicas
20	- Triângulos: < 12.000 por peça
21	- Texturas: 1024×1024 max, embutidas no GLB
22	- ORM: Empacotar AO/Roughness/Metalness em um único canal RGB
23	- Pivôs: Z=0 na base, móveis com pivô inicial no início do trilho
