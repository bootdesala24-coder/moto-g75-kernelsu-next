# Atualização para o KernelSU Next v3.5.0

31 de dezembro de 2026 · Moto G75 5G XT2437-1 · sorap · retbr · W1UQ36H.73-38

Esta atualização é para o aparelho que já funciona com a v3.4.2 integrada.
A base continua em Android 16, patch 2026-04-01 e GKI 6.6.87, KMI
`android15-6.6-8`, páginas de 4 KiB. O proprietário informou que o firmware não
mudou. A versão do kernel exibida por `uname -r` permanece
`6.6.87-android15-8-lab-4k`. O Manager identifica a nova parte integrada
como **v3.5.0, 33808-7, BUILT-IN**. O proprietário confirmou o
funcionamento após reiniciar.

O [modelo do guia](../update/LEIA-ME.txt.in) acompanha a receita.
Use a versão preenchida distribuída no ZIP. A imagem nova atualiza
somente `boot` do slot conferido. Não repita a migração do Magisk.
O pacote e os backups pessoais ficam fora do repositório.

## Fontes e execuções

| Item | Registro |
|---|---|
| Release oficial | [v3.5.0](https://github.com/KernelSU-Next/KernelSU-Next/releases/tag/v3.5.0) |
| Commit do KernelSU Next | [11c5ff88ed5da6dde1ffef055335352a37c36ae6](https://github.com/KernelSU-Next/KernelSU-Next/commit/11c5ff88ed5da6dde1ffef055335352a37c36ae6) |
| Código da compilação | [b21914bba59f7d43e121ea597ff2f83cc8329ceb](https://github.com/bootdesala24-coder/moto-g75-kernelsu-next/commit/b21914bba59f7d43e121ea597ff2f83cc8329ceb) |
| Compilação, Manager e comparação | [Actions 53065539032](https://github.com/bootdesala24-coder/moto-g75-kernelsu-next/actions/runs/53065539032) |
| Material de referência e Manager de recuperação | [Actions 53065859297](https://github.com/bootdesala24-coder/moto-g75-kernelsu-next/actions/runs/53065859297) |
| Simulação dos verificadores no Windows | [Actions 53066241918](https://github.com/bootdesala24-coder/moto-g75-kernelsu-next/actions/runs/53066241918) |
| Receita funcional anterior | [v3.4.2](https://github.com/bootdesala24-coder/moto-g75-kernelsu-next/tree/f70df8d457cd8dd73f245234a084c464382f9e4f) |

O Linux continua em `88d70c0b44bff103947b599e40bb36bd5af92891`, build
14541233. O Clang continua em r510928. [sources.lock.json](../sources.lock.json)
registra os hashes dos insumos. O código do kernel usa o histórico completo
do Git para calcular a versão. A compilação prepara os cabeçalhos UAPI antes
do Kbuild para incluir o programa de preinit arm64 da v3.5.0. A receita
verifica o número da versão, a tag, a UAPI e o certificado esperado do Manager.
Nenhum patch extra de SUSFS, overclock ou alteração térmica foi acrescentado.

O [Manager padrão](https://github.com/KernelSU-Next/KernelSU-Next/releases/download/v3.5.0/KernelSU_Next_v3.5.0_33808-release.apk)
e o anterior tiveram assinatura APK v2 validada pelo apksigner. O certificado
de 998 bytes é o mesmo em ambos e coincide com a identidade do Kbuild.
A [UAPI mudou de 5](https://github.com/KernelSU-Next/KernelSU-Next/blob/v3.4.2/uapi/supercall.h)
[para 7](https://github.com/KernelSU-Next/KernelSU-Next/blob/v3.5.0/uapi/supercall.h).
O [Manager](https://github.com/KernelSU-Next/KernelSU-Next/blob/v3.5.0/manager/app/src/main/java/com/rifsxd/ksunext/Natives.kt)
verifica a igualdade entre as versões da interface. Use o par correspondente.

## Verificações

O [relatório da imagem](validacao-v3.5.0.json) registra a comparação de
9.110 símbolos, a única diferença de configuração em `CONFIG_KSU`, as tabelas
de proteção e a presença do certificado original na lista de confiança.
A verificação reaplica os 3.407 requisitos extraídos dos módulos inspecionados
na v3.4.2. O corpus anterior contém 618 arquivos e 448 binários únicos.
Nenhum módulo do telefone foi substituído ou executado nestes testes.

A configuração incorporada ao kernel coincide byte a byte com a configuração
anterior arquivada para a base lab de 4 KiB. SHA-256
`ccc51db1e9dc8b6ba11185c79e6da72ca204e90d0362445afc9ea94b013f6dd9`.
Isso confirma a configuração e não mede a estabilidade dos drivers em execução.

A etapa de referência extrai a imagem pública do Google do ZIP fixado e
compara o hash do corpo de 36.478.976 bytes com o descritor preservado em
[boot-image-inspection.json](boot-image-inspection.json). O hash com o sal
original correspondeu a `f8a2381b3814b7702190ec421e28b1585099d8946d36c2cb7853b41ebf2bfaa7`.
Esse resultado permite usar o primeiro bloco de 4.096 bytes como modelo
verificado mesmo sem a cópia antiga do proprietário. O bloco tem SHA-256
`639cf724fad173ec8bd25384f52370b0e85e10fe40c2f51ba95d670af4bc55b4`.

A nova imagem mantém o header v4, ramdisk vazio e o kernel sem compressão.
Só o tamanho do kernel muda no cabeçalho. O avbtool recalcula o rodapé para
96 MiB usando as mesmas propriedades e o algoritmo NONE. O empacotador confere
o hash e o conteúdo de novo. A imagem não tem assinatura da Motorola.

No Windows, 29 simulações com ADB e Fastboot falsos exercitaram os slots
a e b, a verificação do backup e erros de identificação, leitura e integridade.
Os arquivos CMD apenas consultam o celular e apresentam comandos manuais.
O bootloader deste aparelho aceitou o teste temporário do boot integrado v3.5.0.

## Como repetir a verificação e o empacotamento

As entradas antigas em `device.json` descrevem o telefone antes da primeira
migração. O histórico confirmado pelo proprietário fica em
[user-confirmed-success.json](user-confirmed-success.json).
O hardware e o firmware atuais precisam coincidir com os dados do pacote.
Os artefatos do Actions são temporários. Salve os ZIPs e confira seus hashes
com o [manifesto](entrega-v3.5.0.json) antes de extrair.

| Artefato | Pasta de extração |
|---|---|
| experimental-reference | `input/reference` |
| experimental-kernelsu-next | `input/ksu` |
| experimental-comparison | `input/comparison` |
| verified-manager-v3.5.0 | `input/manager` |
| g75-public-reference | `input/public` |

Use Python 3.12 e [avbtool.py](https://github.com/aosp-mirror-neo/platform_external_avb/blob/761178607206f4cb2af79ed9eec52d8cbd814adb/avbtool.py)
com SHA-256 `e5a664a38db623da00f080219bc0ee60a640a9dc4a872803616fae4938ac749b`.
A receita recusa outro hash. Execute na raiz da branch da atualização.

```sh
python3 -m unittest discover -s tests -v
python3 -m unittest discover -s analysis -v
python3 scripts/validate.py --inputs
python3 analysis/package_update.py \
  --reference input/reference/reference --ksu input/ksu/kernelsu-next \
  --comparison input/comparison --manager input/manager --public input/public \
  --avbtool input/avbtool.py --commit b21914bba59f7d43e121ea597ff2f83cc8329ceb --run 53065539032 \
  --output entrega --archive MotoG75-KernelSU-Next-v3.5.0.zip
```

O SHA-256 do ZIP muda com os timestamps dos arquivos. Uma recompilação também
gera uma nova chave de laboratório e pode usar pacotes diferentes do runner.
Para outro run, use as duas variantes dele e troque o commit e o número de
execução juntos. Não misture saídas antigas e novas.

## Resultado no aparelho

O teste ocorreu depois da geração dos relatórios de compilação. Segundo o
relato e as capturas de tela do proprietário, o XT2437-1 com firmware
W1UQ36H.73-38 iniciou o Android no teste temporário. O Manager exibiu
`v3.5.0 (33808-7)` em modo `BUILT-IN`.

O Fastboot indicou sucesso ao gravar `boot_a` e `boot_b`. Após reiniciar, o
proprietário confirmou que a v3.5.0 estava em execução com o SELinux em
`Enforcing`. O registro não identifica o slot ativo. Não houve leitura de
volta das partições nem teste de inicialização separado de cada slot.

### Cópia verificada

O [manifesto de entrega](entrega-v3.5.0.json) registra os hashes do ZIP e dos
nove arquivos que ele contém. Estes são os valores do pacote original e da
imagem usada no teste.

| Arquivo | SHA-256 |
|---|---|
| `MotoG75-KernelSU-Next-v3.5.0.zip` | `fc6200fb235e1df4d232f7dc11930e2850af46deb4fca051ef0ccb301491db16` |
| `boot-g75-v3.5.0.img` | `f6ffe40b67b10e92bc5554205f042d8f14b444a5aa168ac85d7f1b4ac06de89e` |
