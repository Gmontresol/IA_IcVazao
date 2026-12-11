#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <U8g2lib.h>
#include <math.h>
#include <string.h>

// ==========================================
// CONFIGURACOES DE REDE E THINGSBOARD
// ==========================================
// Preencha estes valores localmente. Nao compartilhe token nem senha.
const char* ssid = "MONTRESOL";
const char* password = "g28022004";

const char* thingsBoardHost = "mqtt.thingsboard.cloud";
const uint16_t thingsBoardPort = 8883; // MQTT com TLS
const char* thingsBoardToken = "fu63x1s94agvhir75nvl";

// Cole aqui o CONTEUDO PEM completo do arquivo tb-cloud-root-ca.pem
// obtido em Check connectivity no ThingsBoard. Nao cole um comando mosquitto_pub.
const char* thingsBoardRootCA = R"PEM(
-----BEGIN CERTIFICATE-----
MIIEMjCCAxqgAwIBAgIBATANBgkqhkiG9w0BAQUFADB7MQswCQYDVQQGEwJHQjEb
MBkGA1UECAwSR3JlYXRlciBNYW5jaGVzdGVyMRAwDgYDVQQHDAdTYWxmb3JkMRow
GAYDVQQKDBFDb21vZG8gQ0EgTGltaXRlZDEhMB8GA1UEAwwYQUFBIENlcnRpZmlj
YXRlIFNlcnZpY2VzMB4XDTA0MDEwMTAwMDAwMFoXDTI4MTIzMTIzNTk1OVowezEL
MAkGA1UEBhMCR0IxGzAZBgNVBAgMEkdyZWF0ZXIgTWFuY2hlc3RlcjEQMA4GA1UE
BwwHU2FsZm9yZDEaMBgGA1UECgwRQ29tb2RvIENBIExpbWl0ZWQxITAfBgNVBAMM
GEFBQSBDZXJ0aWZpY2F0ZSBTZXJ2aWNlczCCASIwDQYJKoZIhvcNAQEBBQADggEP
ADCCAQoCggEBAL5AnfRu4ep2hxxNRUSOvkbIgwadwSr+GB+O5AL686tdUIoWMQua
BtDFcCLNSS1UY8y2bmhGC1Pqy0wkwLxyTurxFa70VJoSCsN6sjNg4tqJVfMiWPPe
3M/vg4aijJRPn2jymJBGhCfHdr/jzDUsi14HZGWCwEiwqJH5YZ92IFCokcdmtet4
YgNW8IoaE+oxox6gmf049vYnMlhvB/VruPsUK6+3qszWY19zjNoFmag4qMsXeDZR
rOme9Hg6jc8P2ULimAyrL58OAd7vn5lJ8S3frHRNG5i1R8XlKdH5kBjHYpy+g8cm
ez6KJcfA3Z3mNWgQIJ2P2N7Sw4ScDV7oL8kCAwEAAaOBwDCBvTAdBgNVHQ4EFgQU
oBEKIz6W8Qfs4q8p74Klf9AwpLQwDgYDVR0PAQH/BAQDAgEGMA8GA1UdEwEB/wQF
MAMBAf8wewYDVR0fBHQwcjA4oDagNIYyaHR0cDovL2NybC5jb21vZG9jYS5jb20v
QUFBQ2VydGlmaWNhdGVTZXJ2aWNlcy5jcmwwNqA0oDKGMGh0dHA6Ly9jcmwuY29t
b2RvLm5ldC9BQUFDZXJ0aWZpY2F0ZVNlcnZpY2VzLmNybDANBgkqhkiG9w0BAQUF
AAOCAQEACFb8AvCb6P+k+tZ7xkSAzk/ExfYAWMymtrwUSWgEdujm7l3sAg9g1o1Q
GE8mTgHj5rCl7r+8dFRBv/38ErjHT1r0iWAFf2C3BUrz9vHCv8S5dIa2LX1rzNLz
Rt0vxuBqw8M0Ayx9lt1awg6nCpnBBYurDC/zXDrPbDdVCYfeU0BsWO/8tqtlbgT2
G9w84FoVxp7Z8VlIMCFlA2zs6SFz7JsDoeA3raAVGI/6ugLOpyypEBMs1OUIJqsi
l2D4kF501KKaU73yqWjgom7C12yxow+ev+to51byrvLjKzg6CYG1a4XXvi3tPxq3
smPi9WIsgtRqAEFQ8TmDn5XpNpaYbg==
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICjzCCAhWgAwIBAgIQXIuZxVqUxdJxVt7NiYDMJjAKBggqhkjOPQQDAzCBiDEL
MAkGA1UEBhMCVVMxEzARBgNVBAgTCk5ldyBKZXJzZXkxFDASBgNVBAcTC0plcnNl
eSBDaXR5MR4wHAYDVQQKExVUaGUgVVNFUlRSVVNUIE5ldHdvcmsxLjAsBgNVBAMT
JVVTRVJUcnVzdCBFQ0MgQ2VydGlmaWNhdGlvbiBBdXRob3JpdHkwHhcNMTAwMjAx
MDAwMDAwWhcNMzgwMTE4MjM1OTU5WjCBiDELMAkGA1UEBhMCVVMxEzARBgNVBAgT
Ck5ldyBKZXJzZXkxFDASBgNVBAcTC0plcnNleSBDaXR5MR4wHAYDVQQKExVUaGUg
VVNFUlRSVVNUIE5ldHdvcmsxLjAsBgNVBAMTJVVTRVJUcnVzdCBFQ0MgQ2VydGlm
aWNhdGlvbiBBdXRob3JpdHkwdjAQBgcqhkjOPQIBBgUrgQQAIgNiAAQarFRaqflo
I+d61SRvU8Za2EurxtW20eZzca7dnNYMYf3boIkDuAUU7FfO7l0/4iGzzvfUinng
o4N+LZfQYcTxmdwlkWOrfzCjtHDix6EznPO/LlxTsV+zfTJ/ijTjeXmjQjBAMB0G
A1UdDgQWBBQ64QmG1M8ZwpZ2dEl23OA1xmNjmjAOBgNVHQ8BAf8EBAMCAQYwDwYD
VR0TAQH/BAUwAwEB/zAKBggqhkjOPQQDAwNoADBlAjA2Z6EWCNzklwBBHU6+4WMB
zzuqQhFkoJ2UOQIReVx7Hfpkue4WQrO/isIJxOzksU0CMQDpKmFHjFJKS04YcPbW
RNZu9YO6bVi9JNlWSOrvxKJGgYhqOkbRqZtNyWHa0V1Xahg=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICOjCCAcGgAwIBAgIQQvLM2htpN0RfFf51KBC49DAKBggqhkjOPQQDAzBfMQsw
CQYDVQQGEwJHQjEYMBYGA1UEChMPU2VjdGlnbyBMaW1pdGVkMTYwNAYDVQQDEy1T
ZWN0aWdvIFB1YmxpYyBTZXJ2ZXIgQXV0aGVudGljYXRpb24gUm9vdCBFNDYwHhcN
MjEwMzIyMDAwMDAwWhcNNDYwMzIxMjM1OTU5WjBfMQswCQYDVQQGEwJHQjEYMBYG
A1UEChMPU2VjdGlnbyBMaW1pdGVkMTYwNAYDVQQDEy1TZWN0aWdvIFB1YmxpYyBT
ZXJ2ZXIgQXV0aGVudGljYXRpb24gUm9vdCBFNDYwdjAQBgcqhkjOPQIBBgUrgQQA
IgNiAAR2+pmpbiDt+dd34wc7qNs9Xzjoq1WmVk/WSOrsfy2qw7LFeeyZYX8QeccC
WvkEN/U0NSt3zn8gj1KjAIns1aeibVvjS5KToID1AZTc8GgHHs3u/iVStSBDHBv+
6xnOQ6OjQjBAMB0GA1UdDgQWBBTRItpMWfFLXyY4qp3W7usNw/upYTAOBgNVHQ8B
Af8EBAMCAYYwDwYDVR0TAQH/BAUwAwEB/zAKBggqhkjOPQQDAwNnADBkAjAn7qRa
qCG76UeXlImldCBteU/IvZNeWBj7LRoAasm4PdCkT0RHlAFWovgzJQxC36oCMB3q
4S6ILuH5px0CMk7yn2xVdOOurvulGu7t0vzCAxHrRVxgED1cf5kDW21USAGKcw==
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIFazCCA1OgAwIBAgIRAIIQz7DSQONZRGPgu2OCiwAwDQYJKoZIhvcNAQELBQAw
TzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2Vh
cmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDEwHhcNMTUwNjA0MTEwNDM4
WhcNMzUwNjA0MTEwNDM4WjBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJu
ZXQgU2VjdXJpdHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBY
MTCCAiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBAK3oJHP0FDfzm54rVygc
h77ct984kIxuPOZXoHj3dcKi/vVqbvYATyjb3miGbESTtrFj/RQSa78f0uoxmyF+
0TM8ukj13Xnfs7j/EvEhmkvBioZxaUpmZmyPfjxwv60pIgbz5MDmgK7iS4+3mX6U
A5/TR5d8mUgjU+g4rk8Kb4Mu0UlXjIB0ttov0DiNewNwIRt18jA8+o+u3dpjq+sW
T8KOEUt+zwvo/7V3LvSye0rgTBIlDHCNAymg4VMk7BPZ7hm/ELNKjD+Jo2FR3qyH
B5T0Y3HsLuJvW5iB4YlcNHlsdu87kGJ55tukmi8mxdAQ4Q7e2RCOFvu396j3x+UC
B5iPNgiV5+I3lg02dZ77DnKxHZu8A/lJBdiB3QW0KtZB6awBdpUKD9jf1b0SHzUv
KBds0pjBqAlkd25HN7rOrFleaJ1/ctaJxQZBKT5ZPt0m9STJEadao0xAH0ahmbWn
OlFuhjuefXKnEgV4We0+UXgVCwOPjdAvBbI+e0ocS3MFEvzG6uBQE3xDk3SzynTn
jh8BCNAw1FtxNrQHusEwMFxIt4I7mKZ9YIqioymCzLq9gwQbooMDQaHWBfEbwrbw
qHyGO0aoSCqI3Haadr8faqU9GY/rOPNk3sgrDQoo//fb4hVC1CLQJ13hef4Y53CI
rU7m2Ys6xt0nUW7/vGT1M0NPAgMBAAGjQjBAMA4GA1UdDwEB/wQEAwIBBjAPBgNV
HRMBAf8EBTADAQH/MB0GA1UdDgQWBBR5tFnme7bl5AFzgAiIyBpY9umbbjANBgkq
hkiG9w0BAQsFAAOCAgEAVR9YqbyyqFDQDLHYGmkgJykIrGF1XIpu+ILlaS/V9lZL
ubhzEFnTIZd+50xx+7LSYK05qAvqFyFWhfFQDlnrzuBZ6brJFe+GnY+EgPbk6ZGQ
3BebYhtF8GaV0nxvwuo77x/Py9auJ/GpsMiu/X1+mvoiBOv/2X/qkSsisRcOj/KK
NFtY2PwByVS5uCbMiogziUwthDyC3+6WVwW6LLv3xLfHTjuCvjHIInNzktHCgKQ5
ORAzI4JMPJ+GslWYHb4phowim57iaztXOoJwTdwJx4nLCgdNbOhdjsnvzqvHu7Ur
TkXWStAmzOVyyghqpZXjFaH3pO3JLF+l+/+sKAIuvtd7u+Nxe5AW0wdeRlN8NwdC
jNPElpzVmbUq4JUagEiuTDkHzsxHpFKVK7q4+63SM1N95R1NbdWhscdCb+ZAJzVc
oyi3B43njTOQ5yOf+1CceWxG1bQVs5ZufpsMljq4Ui0/1lvh+wjChP4kqKOJ2qxq
4RgqsahDYVvTH9w7jXbyLeiNdd8XM2w9U/t7y0Ff/9yi0GE44Za4rF2LN9d11TPA
mRGunUHBcnWEvgJBQl9nJEiU0Zsnvgc/ubhPgXRR4Xq37Z0j4r7g1SgEEzwxA57d
emyPxgcYxn/eR44/KJ4EBs+lVDR3veyJm+kXQ99b21/+jh5Xos1AnX5iItreGCc=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICGzCCAaGgAwIBAgIQQdKd0XLq7qeAwSxs6S+HUjAKBggqhkjOPQQDAzBPMQsw
CQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJuZXQgU2VjdXJpdHkgUmVzZWFyY2gg
R3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBYMjAeFw0yMDA5MDQwMDAwMDBaFw00
MDA5MTcxNjAwMDBaME8xCzAJBgNVBAYTAlVTMSkwJwYDVQQKEyBJbnRlcm5ldCBT
ZWN1cml0eSBSZXNlYXJjaCBHcm91cDEVMBMGA1UEAxMMSVNSRyBSb290IFgyMHYw
EAYHKoZIzj0CAQYFK4EEACIDYgAEzZvVn4CDCuwJSvMWSj5cz3es3mcFDR0HttwW
+1qLFNvicWDEukWVEYmO6gbf9yoWHKS5xcUy4APgHoIYOIvXRdgKam7mAHf7AlF9
ItgKbppbd9/w+kHsOdx1ymgHDB/qo0IwQDAOBgNVHQ8BAf8EBAMCAQYwDwYDVR0T
AQH/BAUwAwEB/zAdBgNVHQ4EFgQUfEKWrt5LSDv6kviejM9ti6lyN5UwCgYIKoZI
zj0EAwMDaAAwZQIwe3lORlCEwkSHRhtFcP9Ymd70/aTSVaYgLXTWNLxBo1BfASdW
tL4ndQavEi51mI38AjEAi/V3bNTIZargCyzuFJ0nN6T5U6VR5CmD1/iQMVtCnwr1
/q4AaOeMSQ+2b1tbFfLn
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIFKTCCAxGgAwIBAgIRAOxGNJNgz0sP+KmC2Tqpyj0wDQYJKoZIhvcNAQELBQAw
LjELMAkGA1UEBhMCVVMxDTALBgNVBAoTBElTUkcxEDAOBgNVBAMTB1Jvb3QgWVIw
HhcNMjUwOTAzMDAwMDAwWhcNNDUwOTAyMjM1OTU5WjAuMQswCQYDVQQGEwJVUzEN
MAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZUjCCAiIwDQYJKoZIhvcNAQEB
BQADggIPADCCAgoCggIBANvGJnN78CTJdWL3+eGfsLN5TrNBJs+VH9hRXqRbwxu9
sGNiB0BD1fcOxbSUQCJIM1xE13Db+5Cw1w0s0EBYsvuIP/6joF0w8cuImbgR1OGg
YbSQ4OpzI+DG8SGuTlcE873OCS+kh3srlo6vl43M5OJg4Aeo1sfHp6kTJDoIiFBN
JAY+OKfX/FUvYKuhjT+no49lmqmupSBI5PkBQiqrEGtWU5uxU/cQWHGu8jSjFBzn
ZqvbNPLMXMLFxCb3WTfrJBXXjqvWG+v4bjzxjjeAtOlU7qarRDvNOyAuQYLln904
M+faKx8hnLCpJ15ZqaEgcNlY+9MMWcC5yvL2A2j3l9+2buggZX+dOE91zYmIdawT
vSZuVvlbRrAlLxIB6pwMBjneXCjYQ8+3BCCjssbSNpZU3hTcBDdhfAlEDlYr6pEa
tnMdmDT5BqnKC92bd0EhM1fbLHioLccLCuievT8ZkPhZrq7Mii7gNXAcUEAR8+lz
Yal+9zTg7C5DALyVOeG/CqfRAMn1KSHCR0NSA6P8tn/mGRlnCct5rtVCLnVySVpU
6H1qGg3DgTOuskf8eahTMiYbI5ezPJmO5ertalskQ1utp74+eDy92PI4ftHKTbq9
IWhH4YZKh3WnJEIt+oQvlYZbY8tpEroKrFB6PFGzrJIDRyts4HqvuH52RFj2zv/B
AgMBAAGjQjBAMA4GA1UdDwEB/wQEAwIBBjAPBgNVHRMBAf8EBTADAQH/MB0GA1Ud
DgQWBBTe51tg0CJtQCh9Pw0B/qS1UrRRlDANBgkqhkiG9w0BAQsFAAOCAgEAWHnf
713Bdkq7t5yN2dNIgQakUb94X9WuyhMEHHkgx4oDpSUlnG0w4g94MoqaEUE31ZjR
LU7L5LD1g9ujFHTQu8AD215AHMVQFbm6j8hQxdXHAzDajFNQnOlDJrLjzIx176oy
AjvUtejZx2NNmdb5fd0WGVGsCdoAJ3N8ozo7ajE8t6vfxStZb4BQ9WYJGHUDrv2N
i5tJF6CNiPnlzs3BUfECRbE4JSk+jvy8+VoGiFE8qsH/j78x2fjgQhAQFV7P7Zxy
dBTZ1wEkNpZNW2qnaK1SKBLa+xf6E06YRIq5uaI+HWH8SY1y5VbRgzq40EKg3yxP
06fz+uYAUIFJoLNfhwRCc3Q6pQVuMX3yAjHAes4gk4moGcLQ5p7HAh39yeylZc1J
41sx/jKwLIkPE6Rr1Nf4pxdsxf9SA4yOEiAkDgq04DVxn8hgYFdUtBCuiuVC2heA
EiqVEa+8QZjuw8Gj0EbHXcRd1nInvGqRS1o9Is7YBdQN57X1AYveGBNNqjICSb7c
awuw1EawTDrs13VUlJVEsbQ0/O/1aaV73mCdOQ8azqL2KTv1Ewu1xbquE2S+kdQU
To9TUwat3wUA6cwXh1EfpS/3fJ0aGah5hdpRyoCLDlsSn8tkrjMfFFX0viC+GxHc
sI1ANRYvqSFC2X1VRZfDg+wD6E21BccmifG4yWc=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIB2TCCAWCgAwIBAgIRAKQCa6LvbHwg1AR+XmWmk4AwCgYIKoZIzj0EAwMwLjEL
MAkGA1UEBhMCVVMxDTALBgNVBAoTBElTUkcxEDAOBgNVBAMTB1Jvb3QgWUUwHhcN
MjUwOTAzMDAwMDAwWhcNNDUwOTAyMjM1OTU5WjAuMQswCQYDVQQGEwJVUzENMAsG
A1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZRTB2MBAGByqGSM49AgEGBSuBBAAi
A2IABDwS/6vhrcVqcbBo+wgdI3fwn9x7DNJJOY/lTOti0vkwuRN87RhEhTH17E7X
yFjWsPYhIPt/wzOqxTd2b+4ZJNy9ID04YywF9U5zasDVyGSNErVNtz8uSGh5izW8
7j77GaNCMEAwDgYDVR0PAQH/BAQDAgEGMA8GA1UdEwEB/wQFMAMBAf8wHQYDVR0O
BBYEFKPIJlqOoUzQNWP8myPIOq5W809WMAoGCCqGSM49BAMDA2cAMGQCMHhMr8N9
LdL1VQKs9BdV81r76eXRB6mtjuNjzk6/lBsPNToWLTDzGYgtQKO1jl63uAIwGV7m
onyF377c+MM1oqVNs17sgu7F9YKZwgLmVbeOMDbKAXHtKMDLbiGllCcs8f47
-----END CERTIFICATE-----
)PEM";

WiFiClientSecure secureClient;
PubSubClient mqttClient(secureClient);

const char* topicoTelemetria = "v1/devices/me/telemetry";
const char* topicoRPC = "v1/devices/me/rpc/request/+";

// ==========================================
// CONFIGURACOES DO SENSOR YF-S201
// ==========================================
const int pinSensorVazao = 32;
const float pulsosPorLitro = 450.0f; // Valor nominal; calibre com volume conhecido.
const unsigned long intervaloLeitura = 1000;
const unsigned long intervaloEnvio = 20000;
const unsigned long intervaloReconexaoMQTT = 5000;
const int tamanhoJanela = 20;

// Defina os limites reais do seu processo, em L/min, antes de usar recomendacoes.
// A regra nao recomenda acao enquanto a faixa estiver invalida (zero <= zero).
const float vazaoMinimaAlvo = 0.0f;
const float vazaoMaximaAlvo = 0.0f;

volatile uint32_t contadorPulsos = 0;
portMUX_TYPE travaPulsos = portMUX_INITIALIZER_UNLOCKED;

unsigned long tempoAnteriorSensor = 0;
unsigned long tempoAnteriorEnvio = 0;
unsigned long tempoAnteriorReconexao = 0;

float vazaoLPM = 0.0f;
float volumeTotal = 0.0f;
float amostrasVazao[tamanhoJanela] = {0};
int quantidadeAmostras = 0;
int proximaAmostra = 0;
uint32_t pulsosDesdeEnvio = 0;

// ==========================================
// OLED I2C SH1106 128x64 INTEGRADO NA PLACA
// ESP32 classico: SDA = GPIO21, SCL = GPIO22
// O construtor recebe primeiro SCL e depois SDA.
// ==========================================
const int pinoSDA_OLED = 21;
const int pinoSCL_OLED = 22;
const unsigned long tempoExibicaoRetorno = 8000;

U8G2_SH1106_128X64_NONAME_F_HW_I2C tela(
  U8G2_R0, U8X8_PIN_NONE, pinoSCL_OLED, pinoSDA_OLED
);
bool telaPronta = false;
unsigned long exibirRetornoAte = 0;
char ultimaAcao[16] = "";
int confiancaPercentual = -1;

// ==========================================
// INTERRUPCAO DO SENSOR
// ==========================================
void IRAM_ATTR contarPulsos() {
  portENTER_CRITICAL_ISR(&travaPulsos);
  contadorPulsos++;
  portEXIT_CRITICAL_ISR(&travaPulsos);
}

// ==========================================
// FUNCOES DO OLED
// ==========================================
void mostrarMensagemOLED(const char* linha1, const char* linha2) {
  if (!telaPronta) return;

  tela.clearBuffer();
  tela.setFont(u8g2_font_6x12_tf);
  tela.drawStr(0, 22, linha1);
  tela.drawStr(0, 44, linha2);
  tela.sendBuffer();
}

void mostrarLeituraNoOLED() {
  if (!telaPronta) return;

  char linha[32];
  tela.clearBuffer();
  tela.setFont(u8g2_font_6x12_tf);
  tela.drawStr(0, 13, "MEDICAO DE VAZAO");
  tela.drawHLine(0, 18, 128);

  snprintf(linha, sizeof(linha), "Vazao: %.2f L/min", vazaoLPM);
  tela.drawStr(0, 35, linha);

  snprintf(linha, sizeof(linha), "Total: %.2f L", volumeTotal);
  tela.drawStr(0, 53, linha);
  tela.sendBuffer();
}

void mostrarRetornoNoOLED() {
  if (!telaPronta) return;

  char linhaConfianca[24];
  tela.clearBuffer();
  tela.setFont(u8g2_font_6x12_tf);
  tela.drawStr(0, 13, "RECOMENDACAO");
  tela.drawHLine(0, 18, 128);

  tela.setFont(u8g2_font_9x15B_tf);
  tela.drawStr(0, 39, ultimaAcao);

  tela.setFont(u8g2_font_6x12_tf);
  if (confiancaPercentual >= 0) {
    snprintf(linhaConfianca, sizeof(linhaConfianca), "Confianca: %d%%", confiancaPercentual);
  } else {
    snprintf(linhaConfianca, sizeof(linhaConfianca), "Retorno recebido");
  }
  tela.drawStr(0, 57, linhaConfianca);
  tela.sendBuffer();

  exibirRetornoAte = millis() + tempoExibicaoRetorno;
}

// ==========================================
// CALCULO ESTATISTICO DA JANELA
// ==========================================
void guardarAmostra(float valor) {
  amostrasVazao[proximaAmostra] = valor;
  proximaAmostra = (proximaAmostra + 1) % tamanhoJanela;
  if (quantidadeAmostras < tamanhoJanela) quantidadeAmostras++;
}

float calcularMediaVazao() {
  if (quantidadeAmostras == 0) return 0.0f;
  float soma = 0.0f;
  for (int i = 0; i < quantidadeAmostras; i++) soma += amostrasVazao[i];
  return soma / quantidadeAmostras;
}

float calcularDesvioPadrao(float media) {
  if (quantidadeAmostras < 2) return 0.0f;
  float somaQuadrados = 0.0f;
  for (int i = 0; i < quantidadeAmostras; i++) {
    float diferenca = amostrasVazao[i] - media;
    somaQuadrados += diferenca * diferenca;
  }
  return sqrtf(somaQuadrados / (quantidadeAmostras - 1));
}

// ==========================================
// CONEXAO WI-FI
// ==========================================
void conectarWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  Serial.print("Conectando ao Wi-Fi...");
  mostrarMensagemOLED("Conectando Wi-Fi", "Aguarde...");

  unsigned long inicioTentativa = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - inicioTentativa < 20000) {
    delay(250);
    Serial.print(".");
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nWi-Fi conectado com sucesso!");
    Serial.print("IP: ");
    Serial.println(WiFi.localIP());
    mostrarMensagemOLED("Wi-Fi conectado", "Iniciando MQTT");
  } else {
    Serial.println("\nWi-Fi indisponivel. Nova tentativa em seguida.");
    mostrarMensagemOLED("Falha no Wi-Fi", "Confira rede/senha");
  }
}

// ==========================================
// RECEBIMENTO E RESPOSTA RPC
// ==========================================
void responderRPC(const char* identificador, bool recebido, const char* acao) {
  char topicoResposta[100];
  snprintf(topicoResposta, sizeof(topicoResposta),
           "v1/devices/me/rpc/response/%s", identificador);

  StaticJsonDocument<192> resposta;
  resposta["received"] = recebido;
  resposta["applied"] = false; // Modo consultivo; nenhum atuador e acionado.
  resposta["mode"] = "advisory";
  if (acao != nullptr) resposta["action"] = acao;

  char mensagem[192];
  size_t tamanhoMensagem = serializeJson(resposta, mensagem, sizeof(mensagem));
  mqttClient.publish(topicoResposta, mensagem, tamanhoMensagem);
}

void receberRPC(char* topico, byte* payload, unsigned int tamanho) {
  StaticJsonDocument<512> requisicao;
  DeserializationError erro = deserializeJson(requisicao, payload, tamanho);
  const char* ultimaBarra = strrchr(topico, '/');
  const char* identificador = ultimaBarra ? ultimaBarra + 1 : "0";

  if (erro) {
    Serial.println("Erro ao interpretar a mensagem RPC.");
    responderRPC(identificador, false, "");
    return;
  }

  const char* metodo = requisicao["method"] | "";
  JsonObjectConst parametros = requisicao["params"].as<JsonObjectConst>();
  const char* acao = parametros["action"] | "unknown";

  if (strcmp(metodo, "flowRecommendation") == 0) {
    const char* acaoOLED = strcmp(acao, "increase") == 0 ? "AUMENTAR" :
                           strcmp(acao, "decrease") == 0 ? "DIMINUIR" :
                           strcmp(acao, "hold") == 0 ? "MANTER" : acao;
    snprintf(ultimaAcao, sizeof(ultimaAcao), "%s", acaoOLED);

    float confianca = parametros["confidence"] | -1.0f;
    confiancaPercentual = confianca >= 0.0f ? (int)(confianca * 100.0f + 0.5f) : -1;
    mostrarRetornoNoOLED();

    Serial.print("Recomendacao recebida: ");
    Serial.println(acao);
    Serial.print("Motivo: ");
    Serial.println(parametros["reason"] | "nao informado");
    Serial.println("Modo consultivo: nenhum atuador foi acionado.");
    responderRPC(identificador, true, acao);
  } else {
    Serial.print("Metodo RPC desconhecido: ");
    Serial.println(metodo);
    responderRPC(identificador, false, acao);
  }
}

// ==========================================
// CONEXAO MQTT COM THINGSBOARD
// ==========================================
void conectarMQTT() {
  if (mqttClient.connected() || WiFi.status() != WL_CONNECTED) return;
  if (millis() - tempoAnteriorReconexao < intervaloReconexaoMQTT) return;
  tempoAnteriorReconexao = millis();

  Serial.print("Conectando ao ThingsBoard MQTT...");
  if (mqttClient.connect("ESP32_Vazao_01", thingsBoardToken, nullptr)) {
    Serial.println(" conectado.");
    mqttClient.subscribe(topicoRPC, 1);
    mqttClient.publish("v1/devices/me/attributes", "{\"online\":true}");
    mostrarMensagemOLED("MQTT conectado", "Lendo vazao...");
  } else {
    Serial.print(" falha. Estado MQTT: ");
    Serial.println(mqttClient.state());
  }
}

// ==========================================
// LEITURA DO SENSOR E TELEMETRIA
// ==========================================
void lerSensorVazao() {
  unsigned long agora = millis();
  if (agora - tempoAnteriorSensor < intervaloLeitura) return;

  uint32_t pulsosLidos;
  portENTER_CRITICAL(&travaPulsos);
  pulsosLidos = contadorPulsos;
  contadorPulsos = 0;
  portEXIT_CRITICAL(&travaPulsos);

  unsigned long tempoDecorrido = agora - tempoAnteriorSensor;
  tempoAnteriorSensor = agora;

  vazaoLPM = (pulsosLidos * 60000.0f) / (tempoDecorrido * pulsosPorLitro);
  volumeTotal += pulsosLidos / pulsosPorLitro;
  pulsosDesdeEnvio += pulsosLidos;
  guardarAmostra(vazaoLPM);

  Serial.print("Vazao: ");
  Serial.print(vazaoLPM, 3);
  Serial.print(" L/min | Volume Total: ");
  Serial.print(volumeTotal, 3);
  Serial.println(" L");

  if (exibirRetornoAte == 0 || (int32_t)(millis() - exibirRetornoAte) >= 0) {
    mostrarLeituraNoOLED();
  }
}

void enviarTelemetria() {
  if (!mqttClient.connected()) return;

  float mediaVazao = calcularMediaVazao();
  float desvioVazao = calcularDesvioPadrao(mediaVazao);

  StaticJsonDocument<512> dados;
  dados["flow_lpm"] = vazaoLPM;
  dados["volume_total_l"] = volumeTotal;
  dados["flow_mean_lpm"] = mediaVazao;
  dados["flow_std_lpm"] = desvioVazao;
  dados["target_min_lpm"] = vazaoMinimaAlvo;
  dados["target_max_lpm"] = vazaoMaximaAlvo;
  dados["pulse_count"] = pulsosDesdeEnvio;

  char mensagem[512];
  size_t tamanhoMensagem = serializeJson(dados, mensagem, sizeof(mensagem));
  bool enviado = mqttClient.publish(topicoTelemetria, mensagem, tamanhoMensagem);

  if (enviado) {
    Serial.println("---> Telemetria enviada ao ThingsBoard com sucesso!");
    Serial.println(mensagem);
    pulsosDesdeEnvio = 0;
  } else {
    Serial.println("---> Erro ao enviar telemetria MQTT.");
  }
}

// ==========================================
// INICIALIZACAO
// ==========================================
void setup() {
  Serial.begin(115200);

  // 1. Inicializa o OLED SH1106 soldado na placa.
  tela.begin();
  telaPronta = true;
  mostrarMensagemOLED("Sistema de vazao", "Inicializando...");
  Serial.println("OLED SH1106 inicializado.");

  // 2. Inicializa o sensor de vazao.
  pinMode(pinSensorVazao, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(pinSensorVazao), contarPulsos, FALLING);

  // 3. Conecta ao Wi-Fi.
  conectarWiFi();

  // 4. Configura MQTT seguro.
  secureClient.setCACert(thingsBoardRootCA);
  mqttClient.setServer(thingsBoardHost, thingsBoardPort);
  mqttClient.setCallback(receberRPC);
  mqttClient.setKeepAlive(60);
  mqttClient.setSocketTimeout(5);
  mqttClient.setBufferSize(768);

  tempoAnteriorSensor = millis();
  tempoAnteriorEnvio = millis();
  Serial.println("Leitura do sensor de vazao iniciada!");
  Serial.println("-------------------------------------------");
}

void loop() {
  lerSensorVazao();

  if (WiFi.status() != WL_CONNECTED) conectarWiFi();
  conectarMQTT();
  mqttClient.loop();

  if (millis() - tempoAnteriorEnvio >= intervaloEnvio) {
    tempoAnteriorEnvio = millis();
    enviarTelemetria();
  }

  delay(2);
}
