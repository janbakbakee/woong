"""미국 종목 분류표: (티커, 13F 종목명 정규식, 단계, 테마). 위에서부터 첫 일치가 적용된다."""
# (ticker, name regex, stage, theme)
S1,S2,S3=1,2,3
M=[
# 1단계 우량주
('AAPL',r'^APPLE INC',S1,'빅테크'),('MSFT',r'^Microsoft Corp',S1,'빅테크'),('AMZN',r'^Amazon\.?\s?com',S1,'빅테크'),
('GOOGL',r'^Alphabet',S1,'빅테크'),('META',r'^Meta Platforms|^META PLATFORMS',S1,'빅테크'),('NFLX',r'^Netflix',S1,'빅테크'),
('NVDA',r'^NVIDIA',S1,'AI 반도체 대형'),('AVGO',r'^Broadcom',S1,'AI 반도체 대형'),('AMD',r'^Advanced Micro',S1,'AI 반도체 대형'),
('TSM',r'TAIWAN SEMICONDUCTOR',S1,'AI 반도체 대형'),('INTC',r'^INTEL CORP',S1,'AI 반도체 대형'),('QCOM',r'^QUALCOMM',S1,'AI 반도체 대형'),('TXN',r'^TEXAS INSTRS',S1,'AI 반도체 대형'),
('JPM',r'^JPMORGAN',S1,'대형 금융'),('BAC',r'^BANK OF AMER',S1,'대형 금융'),('C',r'^CITIGROUP',S1,'대형 금융'),('WFC',r'^WELLS FARGO',S1,'대형 금융'),
('GS',r'^GOLDMAN SACHS',S1,'대형 금융'),('MS',r'^MORGAN STANLEY',S1,'대형 금융'),('MA',r'^MASTERCARD',S1,'대형 금융'),('V',r'^VISA INC',S1,'대형 금융'),
('AXP',r'^AMERICAN EXPRESS',S1,'대형 금융'),('COF',r'^CAPITAL ONE',S1,'대형 금융'),('BLK',r'^BLACKROCK',S1,'대형 금융'),('SPGI',r'^S&P GLOBAL',S1,'대형 금융'),
('ICE',r'^INTERCONTINENTAL EXCHANGE',S1,'대형 금융'),('CME',r'^CME GROUP',S1,'대형 금융'),('APO',r'^APOLLO GLOBAL',S1,'대형 금융'),('BRK.B',r'^BERKSHIRE HATHAWAY',S1,'대형 금융'),('MCO',r'^MOODYS',S1,'대형 금융'),('CB',r'^CHUBB',S1,'대형 금융'),
('UNH',r'^UNITEDHEALTH',S1,'대형 헬스케어'),('LLY',r'^Eli Lilly',S1,'대형 헬스케어'),('JNJ',r'^JOHNSON & JOHNSON',S1,'대형 헬스케어'),('ABBV',r'^ABBVIE',S1,'대형 헬스케어'),
('MRK',r'^MERCK & CO',S1,'대형 헬스케어'),('ABT',r'^ABBOTT LAB',S1,'대형 헬스케어'),('NVO',r'^NOVO-NORDISK',S1,'대형 헬스케어'),('NVS',r'^NOVARTIS',S1,'대형 헬스케어'),
('TMO',r'^THERMO FISHER',S1,'대형 헬스케어'),('MDT',r'^MEDTRONIC',S1,'대형 헬스케어'),('HUM',r'^HUMANA',S1,'대형 헬스케어'),('GILD',r'^GILEAD',S1,'대형 헬스케어'),('BDX',r'^BECTON DICKINSON',S1,'대형 헬스케어'),('MCK',r'^MCKESSON',S1,'대형 헬스케어'),
('PG',r'^PROCTER & GAMBLE',S1,'필수소비'),('KO',r'^COCA COLA CO',S1,'필수소비'),('PEP',r'^PEPSICO',S1,'필수소비'),('CL',r'^COLGATE',S1,'필수소비'),
('MDLZ',r'^MONDELEZ',S1,'필수소비'),('MCD',r'^MCDONALDS',S1,'필수소비'),('WMT',r'^WALMART',S1,'필수소비'),('COST',r'^COSTCO',S1,'필수소비'),('KR',r'^KROGER',S1,'필수소비'),('SYY',r'^SYSCO',S1,'필수소비'),('KHC',r'^KRAFT HEINZ',S1,'필수소비'),
('XOM',r'^EXXON MOBIL CORP',S1,'에너지 대형'),('CVX',r'^CHEVRON',S1,'에너지 대형'),('BP',r'^BP PLC',S1,'에너지 대형'),('OXY',r'^OCCIDENTAL',S1,'에너지 대형'),('COP',r'^CONOCOPHILLIPS',S1,'에너지 대형'),
# 2단계 소부장
('MU',r'^MICRON TECH',S2,'메모리·스토리지'),('SNDK',r'^SANDISK',S2,'메모리·스토리지'),('WDC',r'^WESTERN DIGITAL',S2,'메모리·스토리지'),('STX',r'^SEAGATE',S2,'메모리·스토리지'),
('ASML',r'^ASML',S2,'반도체 장비·테스트'),('KLAC',r'^KLA CORP',S2,'반도체 장비·테스트'),('TER',r'^Teradyne',S2,'반도체 장비·테스트'),('MKSI',r'^MKS INC',S2,'반도체 장비·테스트'),
('KEYS',r'^KEYSIGHT',S2,'반도체 장비·테스트'),('LRCX',r'^LAM RESEARCH',S2,'반도체 장비·테스트'),('AMAT',r'^APPLIED MATLS',S2,'반도체 장비·테스트'),('SNPS',r'^Synopsys',S2,'반도체 장비·테스트'),('CDNS',r'^CADENCE DESIGN',S2,'반도체 장비·테스트'),
('MRVL',r'^MARVELL',S2,'네트워크·광통신'),('ANET',r'^ARISTA',S2,'네트워크·광통신'),('CIEN',r'^CIENA',S2,'네트워크·광통신'),('MTSI',r'^MACOM',S2,'네트워크·광통신'),
('ALAB',r'^ASTERA LABS',S2,'네트워크·광통신'),('APH',r'^AMPHENOL',S2,'네트워크·광통신'),('NOK',r'^NOKIA',S2,'네트워크·광통신'),('COHR',r'^COHERENT',S2,'네트워크·광통신'),('LITE',r'^LUMENTUM',S2,'네트워크·광통신'),('CSCO',r'^CISCO',S2,'네트워크·광통신'),
('VRT',r'^VERTIV',S2,'전력·냉각 인프라'),('ETN',r'^EATON',S2,'전력·냉각 인프라'),('TT',r'^TRANE',S2,'전력·냉각 인프라'),('GEV',r'^GE VERNOVA',S2,'전력·냉각 인프라'),('PWR',r'^QUANTA SVCS',S2,'전력·냉각 인프라'),('CMI',r'^CUMMINS',S2,'전력·냉각 인프라'),
('CAT',r'^Caterpillar',S2,'산업재·기계'),('PH',r'^PARKER-HANNIFIN',S2,'산업재·기계'),('FERG',r'^FERGUSON',S2,'산업재·기계'),('GWW',r'^WW GRAINGER',S2,'산업재·기계'),('OTIS',r'^OTIS',S2,'산업재·기계'),('MMM',r'^3M Co',S2,'산업재·기계'),('METTLER',r'^METTLER',S2,'산업재·기계'),
('NUE',r'^NUCOR',S2,'소재·철강'),('STLD',r'^STEEL DYNAMICS',S2,'소재·철강'),('CRH',r'^CRH PLC',S2,'소재·철강'),('RPM',r'^RPM INTL',S2,'소재·철강'),('NEM',r'^NEWMONT',S2,'소재·철강'),('FCX',r'^FREEPORT',S2,'소재·철강'),
# 3단계 테마
('PLTR',r'^Palantir',S3,'AI 소프트웨어·클라우드'),('SNOW',r'^Snowflake',S3,'AI 소프트웨어·클라우드'),('NET',r'^Cloudflare',S3,'AI 소프트웨어·클라우드'),('DDOG',r'^Datadog',S3,'AI 소프트웨어·클라우드'),
('CRWV',r'^CoreWeave',S3,'AI 소프트웨어·클라우드'),('NBIS',r'^NEBIUS',S3,'AI 소프트웨어·클라우드'),('IREN',r'^IREN LIMITED',S3,'AI 소프트웨어·클라우드'),('APP',r'^APPLOVIN',S3,'AI 소프트웨어·클라우드'),
('ORCL',r'^ORACLE CORP',S3,'AI 소프트웨어·클라우드'),('PATH',r'^UIPATH',S3,'AI 소프트웨어·클라우드'),('TEAM',r'^ATLASSIAN',S3,'AI 소프트웨어·클라우드'),('TWLO',r'^TWILIO',S3,'AI 소프트웨어·클라우드'),
('U',r'^UNITY SOFTWARE',S3,'AI 소프트웨어·클라우드'),('CRM',r'^SALESFORCE',S3,'AI 소프트웨어·클라우드'),('IBM',r'^INTERNATIONAL BUSINESS MACH',S3,'AI 소프트웨어·클라우드'),('CTSH',r'^COGNIZANT',S3,'AI 소프트웨어·클라우드'),('ACN',r'^ACCENTURE',S3,'AI 소프트웨어·클라우드'),('MDB',r'^MONGODB',S3,'AI 소프트웨어·클라우드'),('NOW',r'^SERVICENOW',S3,'AI 소프트웨어·클라우드'),('ADBE',r'^ADOBE',S3,'AI 소프트웨어·클라우드'),
('RKLB',r'^Rocket Lab',S3,'우주·방산'),('SPACEX',r'^Space Exploration',S3,'우주·방산'),('LMT',r'^Lockheed',S3,'우주·방산'),('RTX',r'^RTX CORP',S3,'우주·방산'),
('BA',r'^BOEING',S3,'우주·방산'),('LHX',r'^L3Harris',S3,'우주·방산'),('HEI',r'^HEICO',S3,'우주·방산'),('WWD',r'^WOODWARD',S3,'우주·방산'),('NOC',r'^NORTHROP',S3,'우주·방산'),('GD',r'^GENERAL DYNAMICS',S3,'우주·방산'),('ASTS',r'^AST SPACEMOBILE',S3,'우주·방산'),
('REGN',r'^REGENERON',S3,'바이오 신약'),('VRTX',r'^VERTEX PHARM',S3,'바이오 신약'),('ARGX',r'^ARGENX',S3,'바이오 신약'),('ONC',r'^BEONE',S3,'바이오 신약'),
('IONS',r'^Ionis',S3,'바이오 신약'),('TWST',r'^Twist Bio',S3,'바이오 신약'),('TXG',r'^10X Genomics',S3,'바이오 신약'),('MDGL',r'^MADRIGAL',S3,'바이오 신약'),
('UTHR',r'^UNITED THERAPEUTICS',S3,'바이오 신약'),('GH',r'^Guardant',S3,'바이오 신약'),('BIIB',r'^BIOGEN',S3,'바이오 신약'),('ROIV',r'^ROIVANT',S3,'바이오 신약'),('INSM',r'^INSMED',S3,'바이오 신약'),('ALNY',r'^ALNYLAM',S3,'바이오 신약'),
('COIN',r'^Coinbase',S3,'크립토·핀테크'),('HOOD',r'^Robinhood',S3,'크립토·핀테크'),('CRCL',r'^Circle Internet',S3,'크립토·핀테크'),('AFRM',r'^AFFIRM',S3,'크립토·핀테크'),('MSTR',r'^STRATEGY INC|^MICROSTRATEGY',S3,'크립토·핀테크'),('SOFI',r'^SOFI',S3,'크립토·핀테크'),
('TSLA',r'^Tesla',S3,'로봇·자율주행'),('ISRG',r'^Intuitive Surgical',S3,'로봇·자율주행'),('SYM',r'^SYMBOTIC',S3,'로봇·자율주행'),
('FTNT',r'^FORTINET',S3,'사이버보안'),('OKTA',r'^OKTA',S3,'사이버보안'),('CRWD',r'^CROWDSTRIKE',S3,'사이버보안'),('PANW',r'^PALO ALTO',S3,'사이버보안'),('ZS',r'^ZSCALER',S3,'사이버보안'),
('PCG',r'^PG&E',S3,'원전·전력 유틸리티'),('XEL',r'^XCEL',S3,'원전·전력 유틸리티'),('DUK',r'^DUKE ENERGY',S3,'원전·전력 유틸리티'),('CEG',r'^CONSTELLATION ENERGY',S3,'원전·전력 유틸리티'),('VST',r'^VISTRA',S3,'원전·전력 유틸리티'),('OKLO',r'^OKLO',S3,'원전·전력 유틸리티'),('CCJ',r'^CAMECO',S3,'원전·전력 유틸리티'),('NEE',r'^NEXTERA',S3,'원전·전력 유틸리티'),('SMR',r'^NUSCALE',S3,'원전·전력 유틸리티'),
]

M+=[('DHR',r'^Danaher',1,'대형 헬스케어'),('SCHW',r'^SCHWAB CHARLES',1,'대형 금융'),('SKHYNIX',r'^SK HYNIX',2,'메모리·스토리지'),('LIN',r'^Linde',2,'소재·철강'),
('FPS',r'^FORGENT POWER',2,'전력·냉각 인프라'),('HPE',r'^HEWLETT PACKARD ENTERPRISE',2,'네트워크·광통신'),('MRNA',r'^MODERNA',3,'바이오 신약')]
