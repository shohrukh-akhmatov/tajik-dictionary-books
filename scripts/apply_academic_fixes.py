import csv, os, sys

ACADEMIC_CORRECTIONS = {
    # 1. Gross mistranslations & severe Oftob errors
    ("истиқоматӣ", "n"): ("adj", "жилой; жилищный", "residential; housing"),
    ("истиқоматӣ", "adj"): ("adj", "жилой; жилищный", "residential; housing"),
    ("гӯрков", "n"): ("n", "могильщик", "gravedigger"),
    ("гӯркан", "n"): ("n", "могильщик", "gravedigger"),
    ("қаламча", "n"): ("n", "черенок; отводок (лозы)", "cutting; slip; vine cutting"),
    ("ботлоқзор", "n"): ("n", "болотистая местность; болото; трясина", "marshland; swamp; bog"),
    ("чоруқ", "n"): ("n", "чарыки (традиционная кожаная обувь)", "traditional rawhide footwear; charuq"),
    ("рӯйбаст", "adv"): ("n", "облицовка; обкладка; обшивка; облицовочный", "facing; cladding; casing; lining"),
    ("рӯйбаст", "n"): ("n", "облицовка; обкладка; обшивка; облицовочный", "facing; cladding; casing; lining"),
    ("офтобзадагӣ", "n"): ("n", "солнечный удар", "sunstroke; heatstroke"),
    ("чеҳра", "adj"): ("n", "лицо; лик; облик; внешность", "face; visage; appearance; look"),
    ("сава", "n"): ("n", "теребление ваты (прутьями); наказание", "carding of cotton; beating; punishment"),
    ("саққо", "adj"): ("n", "шарик (для игры); водонос; пеликан", "small ball; water carrier; pelican"),
    ("норозигӣ", "n"): ("n", "недовольство; несогласие", "discontent; dissatisfaction; disagreement"),
    ("нописандона", "adj"): ("adv", "неодобрительно; недостойно", "disapprovingly; unworthily"),
    ("полуда", "n"): ("n", "полуда (десерт из протёртых фруктов, сахара и крахмала); процеженный сок", "paluda (traditional fruit dessert); strained juice"),
    ("поға", "n"): ("n", "поға (палочка для наматывания хлопка); пучок хлопка", "cotton-winding stick; cotton roll"),
    ("пӯк", "n"): ("adj", "пустой внутри; полый; пустотелый; рыхлый (о древесине); перен. растяпа", "hollow; spongy; empty; scatterbrained"),
    ("афзол", "n"): ("n", "достоинства; добродетели; превосходство (мн. от фазл)", "virtues; merits; excellence"),
    ("кафондан", "v"): ("v", "взрывать; подорвать; раскалывать; разбивать", "to blow up; to explode; to detonate; to split"),
    ("сом", "n"): ("n", "сом (валюта Кыргызстана); уст. опухоль; воспаление", "som (currency of Kyrgyzstan); antique swelling; inflammation"),
    ("айёш", "n"): ("n", "гуляка; кутила; жизнелюб", "reveler; carouser; bon vivant"),
    ("бадахлоқ", "n"): ("adj", "безнравственный; аморальный; распущенный", "immoral; dissolute; ill-mannered"),
    ("беҳушӣ", "n"): ("n", "бессознательное состояние; обморок; бесчувствие", "unconsciousness; faint; swoon"),
    ("васваса", "n"): ("n", "искушение; соблазн; наваждение; мнительность", "temptation; obsession; delusion"),
    ("завлона", "n"): ("n", "оковы; кандалы", "fetters; shackles; chains"),
    ("зодгоҳ", "n"): ("n", "место рождения; родина", "birthplace; homeland"),
    ("кӯррӯда", "n"): ("n", "анат. слепая кишка; аппендикс", "appendix; cecum"),
    ("ноқус", "n"): ("n", "колокол; набат", "bell; alarm bell; chime"),
    ("оташдон", "n"): ("n", "очаг; топка; печь", "hearth; fireplace; stove"),
    ("охирзамон", "n"): ("n", "конец света; судный день; последнее время", "end of the world; judgment day; last times"),
    ("пакана", "n"): ("adj", "низкорослый; малорослый; коротышка", "short; low-stature; dwarf"),
    ("партоб", "n"): ("n", "бросание; кидание; выбросы (отходы); сброс", "throwing; discharge; waste emission"),
    ("саргардон", "n"): ("adj", "растерянный; озабоченный; блуждающий; скитающийся", "confused; perplexed; wandering; stray"),
    ("сегона", "n"): ("adj", "тройной; тройственный", "triple; threefold"),
    ("таҳиягар", "n"): ("n", "режиссёр-постановщик; составитель; разработчик", "producer; stage director; compiler; developer"),
    ("фосид", "adj"): ("adj", "порочный; развращённый; испорченный; гнилой", "vicious; corrupt; spoilt; rotten"),
    ("хум", "n"): ("n", "хум (большой глиняный кувшин); чан", "large clay jar; vat"),
    ("часпак", "n"): ("adj", "липкий; клейкий; наклейка; петля", "sticky; adhesive; sticker"),
    ("шикамча", "n"): ("n", "брюшко; шикамчаи пой: икра ноги", "small belly; calf of leg"),
    ("ёбанда", "n"): ("n", "находящий; находчивый; искатель", "finder; resourceful person; searcher"),
    ("қайла", "n"): ("n", "кайла (подливка, соус с мясом и овощами); жаркое", "kayla (meat and vegetable sauce/gravy); stew"),
    ("песа", "n"): ("adj", "пегий; пёстрый; мед. витилиго; песь; перен. лицемерный", "piebald; vitiligo; hypocritical"),
    ("бемол", "n"): ("n", "бедняк; неимущий", "poor person; indigent; destitute"),
    ("фуқаро", "adj"): ("n", "подданные; граждане; народ; бедняки (мн. от фақир)", "citizens; subjects; common people; the poor"),
    ("ёддоштӣ", "n"): ("adj", "мемуарный; памятный", "memoir; commemorative"),
    ("атроф", "adj"): ("n", "окрестности; стороны; вокруг (мн. от тараф)", "surroundings; environs; vicinity; around"),
    ("бесаранҷом", "n"): ("adj", "взволнованный; обеспокоенный; суетливый; беспокойный", "agitated; anxious; restless; troubled"),
    ("бехатар", "adv"): ("adj", "безопасный; надёжный; безопасно", "safe; secure; safely"),
    ("биноӣ", "adj"): ("n", "зрение; проницательность", "sight; vision; discernment"),
    ("бутпараст", "n"): ("n", "идолопоклонник; язычник", "idolater; pagan"),
    ("бутпарастӣ", "adj"): ("n", "идолопоклонство; язычество", "idolatry; paganism"),
    ("гӯшмоҳӣ", "n"): ("n", "раковина; ракушка", "seashell; shell"),
    ("замбар", "n"): ("n", "носилки", "stretcher; litter; handbarrow"),
    ("илҳомбахш", "n"): ("adj", "вдохновляющий; вдохновенный; вдохновитель", "inspiring; inspirational; inspirer"),
    ("ихтилоф", "n"): ("n", "разногласие; противоречие; конфликт; различие", "disagreement; dispute; friction; conflict"),
    ("йӯрға", "n"): ("n", "иноходь; иноходец", "amble; ambler; pacer (horse)"),
    ("канорӣ", "adj"): ("adj", "крайний; окраинный; периферийный", "peripheral; outer; edge"),
    ("кашкӯл", "n"): ("n", "качкуль (чаша дервиша для подаяний); нищенская сума", "kashkul (dervish begging bowl); pouch"),
    ("каҷрафтор", "adj"): ("adj", "идущий неверным путём; своенравный; поступающий превратно", "perverse; wayward; crooked-walking"),
    ("масхарабозӣ", "n"): ("n", "шутовство; кривлянье; паясничание; насмешка", "buffoonery; clowning; mockery; scoffing"),
    ("номгузорӣ", "n"): ("n", "наречение; присвоение имени; именование", "naming; naming ceremony; designation"),
    ("ноустуворӣ", "n"): ("n", "неустойчивость; непрочность; шаткость; непостоянство", "instability; shakiness; fragility"),
    ("омехтагӣ", "n"): ("n", "смешанность; примесь; помесь; смешение", "admixture; mixed state; crossbreed"),
    ("пайгирӣ", "n"): ("n", "отслеживание; слежение; выслеживание; преследование", "tracking; follow-up; pursuit; monitoring"),
    ("посгоҳ", "n"): ("n", "пост; контрольно-пропускной пункт; застава", "post; checkpoint; guard post"),
    ("саҳмгузор", "n"): ("n", "пайщик; дольщик; вносящий вклад; вкладчик", "contributor; shareholder; stakeholder"),
    ("серғизо", "adj"): ("adj", "питательный; сытный", "nutritious; nourishing; hearty"),
    ("тамаъкорӣ", "n"): ("n", "корыстолюбие; алчность; жадность; мздоимство", "greed; avarice; cupidity; graft"),
    ("фарогир", "adj"): ("adj", "всеохватывающий; всеобъемлющий; комплексный", "comprehensive; all-encompassing; inclusive"),
    ("хоҷа", "n"): ("n", "ходжа; господин; хозяин; почтенный наставник (уст.)", "khwaja; master; lord; venerable elder"),
    ("чапдаст", "adj"): ("n", "левша; леворукий", "left-handed; left-hander; southpaw"),
    ("чошнӣ", "n"): ("n", "проба; отведывание; вкус; букет; приправа", "tasting; degustation; flavor; relish"),
    ("шамшерзан", "n"): ("n", "мечник; фехтовальщик; рубящий саблей", "swordsman; fencer"),
    ("ғоратгар", "n"): ("n", "грабитель; разбойник; мародёр", "robber; plunderer; marauder; looter"),
    ("қарсос", "adj"): ("n", "хлопанье; щёлканье (кнута); хлопки в ладоши", "clapping; snapping; whip cracking; applause"),
    ("ҳамоил", "n"): ("n", "перевязь; портупея; ожерелье; медальон", "baldric; shoulder strap; necklace; medallion"),
    ("ҳиқ-ҳиқ", "n"): ("n", "всхлипывание", "sobbing; sniffling"),
    ("ҳола", "n"): ("n", "гало; ореол вокруг луны или солнца; нимб; аура", "halo; aura; corona; nimbus"),
    ("ҷира", "n"): ("n", "паёк; суточный рацион питания; подённая плата", "ration; daily allowance; daily food quota"),
    ("ҷунун", "n"): ("n", "безумие; сумасшествие; умопомрачение; неистовство", "madness; insanity; frenzy; lunacy"),
    ("бадсиришт", "n"): ("adj", "злонравный; скверный; коварный; дурной природы", "malevolent; evil-natured; ill-disposed"),
    ("бозгуфтан", "v"): ("v", "пересказать; изложить; повторить", "to retell; to recount; to repeat"),
    ("беминнат", "adj"): ("adj", "бескорыстный; чистосердечный; честно заработанный", "disinterested; ungrudging; selfless; honestly earned"),
    ("бастагӣ", "n"): ("n", "зависимость; связь; обусловленность", "dependence; connection; linkage"),
    ("дубаста", "n"): ("adv", "в две смены (дубаста кор кардан); парная поклажа", "in two shifts; double pack"),
    ("истиқрор", "n"): ("n", "установление; упрочение; стабилизация; утверждение", "establishment; consolidation; stabilization"),
    ("лангарчӯб", "n"): ("n", "шест эквилибриста (лангар) для сохранения равновесия", "balancing pole (for tightrope walker)"),
    ("мудаббир", "adj"): ("adj", "находчивый; распорядительный; дальновидный; руководитель", "resourceful; prudent; organizer; administrator"),
    ("газофа", "adj"): ("n", "преувеличение; хвастовство; ложь", "exaggeration; boasting; brag"),
    ("подарҳаво", "adj"): ("adj", "неосновательный; беспочвенный; пустой (о словах); неустойчивый", "groundless; unfounded; flimsy; idle"),
    ("тӯдаситора", "n"): ("n", "звёздное скопление; созвездие", "star cluster; constellation"),
    ("араш", "n"): ("n", "аршин; локоть (традиционная мера длины)", "cubit (traditional measure of length)"),
    ("бозхостан", "v"): ("v", "востребовать; отозвать; допрашивать; привлекать к ответу", "to demand back; to recall; to interrogate; to call to account"),
    ("мулук", "n"): ("n", "цари; правители; государи (мн. от малик)", "kings; rulers; monarchs"),
    ("зобит", "n"): ("n", "офицер; начальник; правитель", "officer; commander; ruler"),
    ("иктисоб", "n"): ("n", "приобретение; овладение (знаниями, навыками)", "acquisition; mastery of knowledge/skills"),
    ("истиғно", "n"): ("n", "состоятельность; независимость от других; великодушие", "independence; self-sufficiency; generosity"),
    ("моҳазар", "n"): ("n", "угощение на скорую руку; то, что есть под рукой", "readily available food; simple refreshment"),
    ("пӯзиш", "n"): ("n", "просьба о прощении; извинение", "apology; plea for forgiveness; excuse"),
    ("пӯянда", "adj"): ("adj", "ищущий; исследующий; быстроходный; скакун", "searching; exploratory; swift-running"),
    ("пӯё", "adj"): ("adj", "динамичный; подвижный; ищущий", "dynamic; questing; restless"),
    ("суроҳӣ", "n"): ("n", "кувшин; графин с узким горлышком", "carafe; decanter; narrow-necked flagon"),
    ("фахфур", "n"): ("n", "фарфор; фаянс (кн.)", "porcelain; china; fine ceramic"),
    ("фурӯъ", "n"): ("n", "ответвления; второстепенные вопросы; ветви (мн. от фаръ)", "branches; offshoots; secondary matters"),
    ("худфаъолӣ", "n"): ("n", "самодеятельность; проявление инициативы; активность", "initiative; self-activity; self-reliance"),
    ("чалиш", "n"): ("n", "борьба; схватка; поединок; чалиш (национальная борьба)", "struggle; bout; chalish (traditional wrestling)"),
    ("шамсия", "n"): ("n", "зонтик от солнца", "parasol; sunshade"),
    ("эҳроқ", "n"): ("n", "сожжение; поджигание (кн.)", "incineration; burning; setting on fire"),
    ("ғамзидо", "adj"): ("adj", "развеивающий грусть; утешающий; успокоительный", "comforting; sorrow-dispelling; soothing"),
    ("ҷасомат", "n"): ("n", "крупное телосложение; дородность; массивность", "corpulence; bulkiness; massiveness"),
    ("ҷилвагарӣ", "n"): ("n", "сияние; блеск; красота; кокетство; проявление", "radiance; brilliance; allure; manifestation"),
    ("анфос", "n"): ("n", "дыхание; вздохи (мн. от нафас)", "breaths; sighs; respiration"),
    ("анвор", "n"): ("n", "лучи; сияние; огни (мн. от нур)", "rays of light; lights; radiance"),
    ("дай", "n"): ("n", "дай (10-й месяц солнечного календаря, зима); мороз, стужа", "Dey (10th solar month, winter); frost"),
    ("де", "n"): ("adv", "вчера (сокр. от дирӯз)", "yesterday"),
    ("зи", "prep"): ("prep", "из; от; с (поэт., сокр. от аз)", "from; of; out of"),
    ("нефа", "n"): ("n", "подгиб, пояс шаровар (для продевания тесьмы/шнурка)", "waistband casing (for drawstring in trousers)"),
    ("тавҷеҳ", "n"): ("n", "разъяснение; истолкование; оправдание; обоснование", "justification; explanation; rationale; interpretation"),

    # 2. Slang & colloquialisms from Oftob
    ("мардонавор", "adj"): ("adj", "мужественный; смелый; отважный; мужественно", "manly; courageous; brave; valiantly"),
    ("ҳавасманд", "n"): ("adj", "заинтересованный; любитель; поощряемый", "interested; amateur; incentivized"),
    ("ҳавасмандӣ", "n"): ("n", "заинтересованность; стимулирование; поощрение", "interest; incentive; stimulation"),
    ("мутакаббир", "n"): ("adj", "высокомерный; гордый; заносчивый", "haughty; arrogant; proud"),
    ("исрофкорӣ", "n"): ("n", "расточительство; мотовство; транжирство", "wastefulness; squandering; extravagance"),
    ("музахрафот", "n"): ("n", "бредни; чушь; вздор; бессмыслица", "nonsense; rubbish; drivel; absurdities"),

    # 3. Precision improvements for classical / academic terms
    ("азоим", "n"): ("n", "заклинания; заговоры (мн. от азимат)", "incantations; spells"),
    ("аламовар", "adv"): ("adj", "печальный; горестный; причиняющий боль", "painful; sorrowful; grievous"),
    ("бадбахт", "n"): ("adj", "несчастный; злополучный; обездоленный; неудачник", "unhappy; unfortunate; wretched; unlucky person"),
    ("бадхашмӣ", "n"): ("n", "злобность; гневливость; вспыльчивость", "ill temper; wrathfulness; fury"),
    ("баёнот", "n"): ("n", "заявление (официальное); разъяснение; меморандум", "official statement; declaration; memorandum"),
    ("бенигоҳубин", "adj"): ("adj", "оставленный без присмотра; запущенный; беспризорный", "unattended; neglected; uncared-for"),
    ("боргирӣ", "n"): ("n", "погрузка; отгрузка; скачивание; загрузка (в IT)", "loading; shipment; download"),
    ("ваҳшигӣ", "n"): ("n", "дикость; зверство; жестокость", "savagery; brutality; cruelty"),
    ("давомнокӣ", "n"): ("n", "длительность; продолжительность", "duration; length; continuance"),
    ("зира", "n"): ("n", "зира; тмин; клубнетмин", "cumin; caraway; zira"),
    ("мурват", "n"): ("n", "винт; шуруп; болт; кран", "screw; bolt; faucet"),
    ("нимсӯз", "adj"): ("adj", "тлеющий; наполовину сгоревший; полуобгорелый", "smoldering; half-burnt"),
    ("масун", "adj"): ("adj", "неприкосновенный; защищённый; иммунный", "immune; protected; immune-guarded"),
    ("мудохила", "n"): ("n", "вмешательство; интервенция", "intervention; interference"),
    ("муттаҳидшавӣ", "n"): ("n", "объединение; сплочение; воссоединение", "unification; consolidation; reunion"),
    ("муҷаррад", "n"): ("adj", "холостой; неженатый; абстрактный; отвлечённый", "unmarried; bachelor; abstract; detached"),
    ("наҷотёфта", "n"): ("adj", "спасённый; выживший; уцелевший", "rescued; saved; survivor"),
    ("нимсола", "n"): ("n", "полугодие; полугодовой", "half-year; semi-annual; semester"),
    ("таблиғот", "n"): ("n", "пропаганда; агитация; реклама", "propaganda; advocacy; publicity; advertising"),
    ("эҳтимолан", "adv"): ("adv", "вероятно; по-видимому; возможно", "probably; presumably; likely"),
    ("ҳамоҳангсозӣ", "n"): ("n", "координация; согласование; синхронизация", "coordination; alignment; synchronization"),
    ("асокир", "n"): ("n", "войска; солдаты; воины (мн. от аскар)", "troops; soldiers; army"),
    ("ақвот", "n"): ("n", "пища; пропитание; продовольствие (мн. от қут)", "sustenance; provisions; food"),
    ("бетоб", "adj"): ("adj", "больной; нездоровый; занемогший; нетерпеливый", "unwell; sick; indisposed; impatient"),
    ("бонафосат", "adj"): ("adj", "изящный; утончённый; изысканный", "graceful; refined; exquisite"),
    ("лахта", "n"): ("n", "сгусток; комок (лахтаи хун — сгусток крови); кусок", "clot (e.g. blood clot); lump; chunk"),
    ("муассирӣ", "n"): ("n", "действенность; эффективность; влиятельность", "effectiveness; efficacy; impact"),
    ("нилгун", "adj"): ("adj", "лазурный; небесно-голубой; тёмно-синий", "azure; sky-blue; indigo-colored"),
    ("санҷид", "n"): ("n", "джида; лох (дерево и плод); китайский финик", "silverberry; oleaster; wild olive"),
    ("соҳирона", "adj"): ("adv", "волшебно; чудесно; изумительно; чарующе", "magically; enchantingly; marvelously"),
    ("сухандон", "n"): ("n", "мастер слова; знаток языка; красноречивый оратор", "master of words; eloquent orator; linguist"),
    ("эҳсонкорӣ", "n"): ("n", "благотворительность; добродеяние; меценатство", "charity; philanthropy; beneficence"),
    ("қирғӣ", "n"): ("n", "зоол. сарыч; ястреб", "buzzard; hawk"),
    ("ҳайвонотхона", "n"): ("n", "зоопарк; зверинец; хлев", "zoo; menagerie; barn"),
    ("ҳаракатдиҳанда", "n"): ("adj", "движущий (қувваи ҳаракатдиҳанда — движущая сила); тех. движитель", "driving; propelling; motive; mover"),
    ("ҷонкоҳ", "adj"): ("adj", "мучительный; терзающий душу; душераздирающий", "harrowing; soul-tormenting; excruciating"),
    ("зубда", "n"): ("n", "сливки; отборная часть; квинтэссенция; лучшее", "cream; quintessence; elite; best part"),
    ("ҳамбазм", "n"): ("n", "сотрапезник; сотоварищ по застолью/веселью", "table companion; feast companion"),
    ("шиштухез", "n"): ("n", "общение; знакомство; поведение (нишастухез)", "social intercourse; association; conduct"),
    ("гирифтахотир", "adj"): ("adj", "огорчённый; подавленный; удручённый; грустный", "distressed; dejected; disheartened; depressed"),
    ("кулчақанд", "n"): ("n", "коржик; сдобное печенье; пряник", "shortbread; biscuit; cookie"),
    ("машваратӣ", "adj"): ("adj", "совещательный; консультативный", "advisory; consultative; deliberative"),
    ("маъмур", "n"): ("n", "администратор; уполномоченный; должностное лицо; чиновник", "administrator; official; commissioner"),
    ("маърифатӣ", "adj"): ("adj", "просветительский; познавательный; культурно-образовательный", "educational; enlightening; cognitive"),
    ("мушакбозӣ", "n"): ("n", "фейерверк; салют; пиротехника", "fireworks; pyrotechnics"),
    ("муҳофиз", "n"): ("n", "страж; защитник; охранник; телохранитель", "guard; protector; defender; bodyguard"),
    ("кашша", "n"): ("n", "кашша (большая плетёная соломенная корзина)", "kashsha (large woven straw basket)"),
    ("мустареҳона", "adv"): ("adv", "беззаботно; беспечно; спокойно", "carefreely; placidly; peacefully"),
    ("кӯчабоғ", "n"): ("n", "аллея; улица среди садов; садовый переулок", "orchard lane; alley between gardens"),
    ("макорим", "n"): ("n", "благородные поступки; щедрость; честь (мн. от макрама)", "noble acts; virtues; honors; generosity"),
    ("хавфовар", "adj"): ("adj", "внушающий страх; страшный; опасный", "formidable; fearsome; frightening; dangerous"),
    ("арған", "n"): ("n", "орган (муз. инструмент, сокр. от арғунун)", "organ (musical instrument)"),
    ("зуруф", "n"): ("n", "посуда; сосуды; ёмкости (мн. от зарф)", "vessels; containers; tableware"),
    ("корбудкун", "adj"): ("adj", "деловой; расторопный; проворный; ловкий", "resourceful; deft; industrious; capable"),
    ("номарбут", "adj"): ("adj", "не относящийся к делу; неуместный; несвязный", "irrelevant; unlinked; disconnected"),
    ("рӯиустухонӣ", "adj"): ("adj", "анат. надкостный; накостный", "periosteal; epipophysial"),
    ("сарутан", "n"): ("n", "одежда; облачение (сарулибос); внешний вид", "attire; complete outfit; appearance"),
    ("узлат", "n"): ("n", "уединение; отшельничество", "solitude; seclusion; retirement"),
    ("узор", "n"): ("n", "щека; лик (кн., рухсор)", "cheek; visage"),
    ("халоиқ", "n"): ("n", "люди; народ; создание (мн. от халқ)", "people; creations; mankind"),
    ("ҷангалзор", "n"): ("n", "лесистая местность; лесные заросли; чаща", "woodland; forest; dense thicket"),
    ("бадмизоҷ", "adj"): ("adj", "с дурным нравом; вздорный; неуживчивый", "ill-tempered; irritable; crabby"),
    ("бароҳат", "adj"): ("adj", "удобный; уютный; комфортный; безмятежный; удобно", "comfortable; cozy; serene; conveniently"),
    ("таблиғ", "n"): ("n", "пропаганда; агитация; реклама; распространение", "propagation; promotion; advocacy; advertisement"),
    ("таблиғотӣ", "adj"): ("adj", "пропагандистский; агитационный; рекламный", "promotional; propaganda; advertising"),
    ("финдуқ", "n"): ("n", "фундук; лесной орех", "hazelnut; filbert"),
    ("якдафъаина", "adj"): ("adj", "одноразовый; разовый", "disposable; one-time; single-use"),
    ("ғайритиҷоратӣ", "adj"): ("adj", "некоммерческий", "nonprofit; non-commercial"),
    ("ҷангалпарварӣ", "n"): ("n", "лесоводство; лесоразведение; лесное хозяйство", "forestry; silviculture; forest management"),
    ("бообрӯ", "adj"): ("adj", "авторитетный; уважаемый; почтенный", "respected; reputable; prestigious"),
    ("нигаҳдор", "n"): ("n", "хранитель; страж; защитник", "keeper; guardian; protector"),
    ("поктинат", "adj"): ("adj", "чистосердечный; добродетельный; благородный", "pure-hearted; virtuous; noble-minded"),
    ("Ҳинд", "n"): ("n", "Индия; р. Инд", "India; Indus river"),
    ("дибо", "n"): ("n", "парча; дорогая шёлковая ткань", "brocade; fine silk"),
    ("қунғуз", "n"): ("n", "жук; навозный жук (гамбӯск)", "beetle; dung beetle"),
    ("аҷам", "n"): ("n", "неарабы (иранцы, таджики); Аджам (страна персов)", "non-Arab (Persians, Tajiks); Ajam (Persia)"),
    ("рубобнавоз", "n"): ("n", "рубабист (музыкант, играющий на рубабе)", "rubab player; rubabist"),
    ("суп-сурх", "adj"): ("adj", "ярко-красный; кумачовый; багряный", "bright red; scarlet; crimson"),
    ("силоҳнок", "adj"): ("adj", "вооружённый", "armed; weapon-bearing"),
    ("яроқдор", "adj"): ("adj", "вооружённый", "armed; weapon-bearing"),
    ("яроқнок", "adj"): ("adj", "вооружённый", "armed; weapon-bearing"),
    ("авҳом", "n"): ("n", "иллюзии; подозрения; домыслы; суеверия (мн. от ваҳм)", "illusions; suspicions; delusions; misgivings"),
    ("баровехтан", "v"): ("v", "подвешивать; развешивать; ополчиться", "to hang up; to suspend; to take up arms against"),
    ("дарахтистон", "n"): ("n", "лесистая местность; лесная роща; лес", "woodland; grove; forest"),
    ("деҳкада", "n"): ("n", "деревня; сельцо; кишлак", "small village; hamlet"),
    ("дижогоҳ", "adj"): ("adj", "разгневанный; грозный; суровый (кн.)", "furious; stern; wrathful"),
    ("рубоиёт", "n"): ("n", "рубаи; четверостишия (мн. от рубоӣ)", "rubaiyat; quatrains"),
    ("самм", "n"): ("n", "яд; отрава (кн.); ушко иглы", "poison; venom; eye of needle"),
    ("макотиб", "n"): ("n", "школы; учебные заведения (мн. от мактаб); письма", "schools; educational institutions; letters"),
}

def apply_fixes(csv_path):
    print(f"Reading {csv_path}...")
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)

    print(f"Total rows: {len(rows)}")

    # Special case: check row 9309 ('сахт' with weird 'неизбывный')
    # Row 9309 in dictionary.csv
    updated_count = 0
    seen_keys = set()

    for idx, r in enumerate(rows, 1):
        tg = r["tg"].strip()
        pos = r["pos"].strip()
        ru = r["ru"].strip()
        en = r["en"].strip()

        # Fix specific bad сахт entry if it's 'неизбывный'
        if tg == "сахт" and "неизбывный" in ru:
            r["ru"] = "твёрдый; крепкий; жёсткий; тяжёлый; трудный; суровый"
            r["en"] = "hard; firm; strong; solid; difficult; severe"
            updated_count += 1
            print(f"Row {idx}: Fixed corrupted 'сахт' entry.")
            continue

        key = (tg, pos)
        if key in ACADEMIC_CORRECTIONS:
            new_pos, new_ru, new_en = ACADEMIC_CORRECTIONS[key]
            
            # Check duplicate conflict before changing POS
            if new_pos != pos:
                new_key = (tg, new_pos)
                # If new_key already exists in dictionary, don't change POS to avoid duplicate
                conflict = any(other_r["tg"].strip() == tg and other_r["pos"].strip() == new_pos for other_idx, other_r in enumerate(rows, 1) if other_idx != idx)
                if conflict:
                    # Keep pos, update ru & en
                    r["ru"] = new_ru
                    r["en"] = new_en
                    updated_count += 1
                    print(f"Row {idx} ({tg}): Kept POS '{pos}' (avoid duplicate) & updated definitions.")
                    continue
                else:
                    r["pos"] = new_pos

            r["ru"] = new_ru
            r["en"] = new_en
            updated_count += 1
            print(f"Row {idx} ({tg}, {r['pos']}): Updated to '{new_ru[:30]}...' | '{new_en[:30]}...'")

    print(f"Total entries updated: {updated_count}")

    # Write back
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Saved {csv_path} successfully.")

if __name__ == "__main__":
    apply_fixes("data/source/dictionary.csv")
