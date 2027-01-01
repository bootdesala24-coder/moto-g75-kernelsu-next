# Moto G75 5G · Compatibilidade com LKM

**Avaliação de 1º de janeiro de 2027.** A família do kernel tem suporte a
módulos carregáveis. No XT2437-1 deste projeto, a confirmação de funcionamento
é da v3.5.0 integrada. Esta avaliação preserva a instalação atual. Nenhuma imagem
LKM foi compilada ou testada no aparelho.

## O que foi confirmado

| Evidência | Resultado | Limite |
|---|---|---|
| Base registrada | XT2437-1, sorap, retbr, W1UQ36H.73-38, Android 16, arm64, páginas de 4 KiB | A análise vale para este firmware. |
| Kernel | 6.6.87, GKI 2.0, KMI `android15-6.6-8` | A família da interface dos módulos vem do kernel. O Android instalado é 16. |
| Teste temporário da v3.5.0 | O bootloader aceitou a imagem e o Android iniciou com o Manager indicando 33808-7, BUILT-IN | O teste cobriu o kernel integrado. |
| Instalação da v3.5.0 | O Fastboot informou sucesso na gravação dos dois boots. Após reiniciar, o proprietário confirmou a v3.5.0 em execução, com SELinux em modo Enforcing. | Sem identificação do slot ativo, leitura posterior das partições ou teste de inicialização independente de cada slot. |
| Módulos da base | Os 3.407 requisitos de símbolos analisados passaram na [validação da versão integrada](validacao-v3.5.0.json). | A comparação se aplica ao conjunto de módulos coletado. Não validou um novo módulo do KernelSU. |

Os registros de compilação continuam com o estado dos testes na data da geração.
A confirmação física acima é posterior e se baseia no relato e nas telas do
proprietário. A estabilidade prolongada e o funcionamento de todos os drivers
continuam sem verificação individual.

## Como interpretar os modos

O [KernelSU Next](https://github.com/KernelSU-Next/KernelSU-Next/blob/v3.5.0/docs/README.md)
informa suporte a LKM em GKI 2.0. A compatibilidade da família permite considerar
essa arquitetura, mas não confirma que um módulo específico carregará no kernel
de fábrica. A [KMI do Android](https://source.android.com/docs/core/architecture/kernel/stable-kmi)
tem limites por versão e ramo do kernel.

No [Manager da v3.5.0](https://github.com/KernelSU-Next/KernelSU-Next/blob/v3.5.0/manager/app/src/main/java/com/rifsxd/ksunext/ui/screen/Home.kt),
o cartão de execução mostra o modo do KernelSU. O campo de versão do SuSFS
identifica separadamente a variante desse componente. É possível ver
`BUILT-IN` no primeiro e `GKI-LKM` no segundo. A existência do segundo rótulo
não demonstra que o kernel de fábrica esteja em uso.

## O que o teste anterior cobre

A [imagem de boot verificada](validacao-v3.5.0.json) contém um kernel integrado
de 36.723.200 bytes e zero bytes de ramdisk. A [inspeção de init_boot](init-boot-image-inspection.json)
mostrou a partição separada de 8 MiB que contém o ramdisk genérico.
Esse layout é documentado pelo [AOSP](https://source.android.com/docs/core/architecture/partitions/generic-boot).
O teste temporário anterior usou o restante da cadeia de inicialização que já
estava instalado. Seu sucesso não demonstra que uma mudança nessa outra
partição funcionaria ou seria reversível pelo mesmo procedimento.

O carregamento de um módulo preserva o kernel que já está em uso. Não restaura
automaticamente um kernel de fábrica que tenha sido substituído. O formato de
carregamento também não comprova certificação do sistema. Os [critérios do Google](https://developer.android.com/google/play/integrity/verdicts?hl=pt-br)
avaliam o estado da inicialização e do sistema separadamente.

## Referência de recuperação

A [execução 53065539032](https://github.com/bootdesala24-coder/moto-g75-kernelsu-next/actions/runs/53065539032)
gerou a base que passou no teste do aparelho. O ZIP preservado foi conferido
novamente contra o [manifesto de entrega](entrega-v3.5.0.json), incluindo os
nove arquivos. Sua única imagem é o boot integrado v3.5.0. Os relatórios das
imagens de fábrica contêm metadados e hashes. Eles não substituem os binários
nem um backup completo dos dados do aparelho.

| Arquivo preservado | SHA-256 |
|---|---|
| `MotoG75-KernelSU-Next-v3.5.0.zip` | `fc6200fb235e1df4d232f7dc11930e2850af46deb4fca051ef0ccb301491db16` |
| `boot-g75-v3.5.0.img` | `f6ffe40b67b10e92bc5554205f042d8f14b444a5aa168ac85d7f1b4ac06de89e` |

Preserve a cópia funcional fora do telefone. Em testes futuros, evite alterar
os dois slots de uma vez para manter a possibilidade de retorno prevista na
[arquitetura A/B](https://source.android.com/docs/core/ota/ab). A gravação
anterior em ambos os slots substituiu os dois boots anteriores. Não há
confirmação de que o sistema completo dos dois slots seja idêntico.
