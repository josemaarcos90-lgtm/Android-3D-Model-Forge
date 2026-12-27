# Registro de Peças de Móveis

Status de implementação conforme skill mansion-asset-forge.

## Peças Concluídas
- [x] `mansion_nightstand` - Mesa de cabeceira (0.6m × 0.5m × 0.45m)
  - Gerador: `scripts/mansion_nightstand.py`
  - Validador: `scripts/validate_furniture.py`
  - Status: Implementado, CI passou ✓
- [x] `mansion_dresser` - Cômoda americana 80s (1.2m × 0.5m × 0.9m)
  - Gerador: `scripts/mansion_dresser.py`
  - Validador: `scripts/validate_furniture.py`
  - Status: Gerado, validando...

## Peças Pendentes
- [ ] Outros móveis (guarda-roupa, mesa de centro, etc.)

## Especificações Técnicas
- Triângulos: < 12.000 por peça
- Texturas: 1024×1024 max, embutidas no GLB
- ORM: Empacotar AO/Roughness/Metalness em um único canal RGB
- Pivôs: Z=0 na base, móveis com pivô inicial no início do trilho