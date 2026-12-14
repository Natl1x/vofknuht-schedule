"""Build the editable PowerPoint presentation for laboratory work 9.

Run: uv run --with python-pptx python presentation/build_lab09.py
"""
from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'presentation' / 'lab09.pptx'
SHOT = ROOT / 'lab-reports' / 'screenshots'
P = Presentation()
P.slide_width, P.slide_height = Inches(13.333), Inches(7.5)
BG = RGBColor(244, 247, 248)
INK = RGBColor(31, 42, 52)
MUTED = RGBColor(91, 107, 119)
BLUE = RGBColor(20, 83, 101)
PALE = RGBColor(226, 237, 239)
NAVY = RGBColor(17, 43, 54)
LIGHT = RGBColor(218, 240, 237)
WHITE = RGBColor(255, 255, 255)
BORDER = RGBColor(208, 219, 225)


def box(slide, x, y, w, h, fill=WHITE, line=BORDER, radius=True):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                   Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid(); shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = line
    if radius:
        try: shape.adjustments[0] = 0.08
        except (IndexError, ValueError): pass
    return shape


def text(slide, value, x, y, w, h, size=20, color=INK, bold=False, align=None):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame; frame.clear(); frame.word_wrap = True
    frame.margin_left = frame.margin_right = Inches(.02)
    frame.margin_top = frame.margin_bottom = Inches(.02)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, line in enumerate(value.split('\n')):
        paragraph = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        paragraph.text = line
        paragraph.font.name = 'Aptos'
        paragraph.font.size = Pt(size)
        paragraph.font.bold = bold
        paragraph.font.color.rgb = color
        paragraph.space_after = Pt(5)
        if align is not None: paragraph.alignment = align
    return shape


def slide(title, kicker):
    s = P.slides.add_slide(P.slide_layouts[6])
    first = len(P.slides) == 1
    s.background.fill.solid(); s.background.fill.fore_color.rgb = NAVY if first else BG
    box(s, .52, .5, .08, 6.48, LIGHT if first else BLUE, LIGHT if first else BLUE, False)
    text(s, kicker.upper(), .86, .46, 10.8, .38, 12, LIGHT if first else BLUE, True)
    text(s, title, .86, .89, 11.6, .93, 31, WHITE if first else INK, True)
    if not first:
        box(s, .86, 1.74, 11.5, .02, BORDER, BORDER, False)
        text(s, f'{len(P.slides):02d}', 11.58, .45, .75, .4, 16, BLUE, True, PP_ALIGN.RIGHT)
    text(s, f'ВоФК НУХТ  •  Максим Яцків  •  {len(P.slides):02d} / 16', .86, 7.09, 11.6, .22, 10, LIGHT if first else MUTED)
    return s


def bullets(s, items, x=.97, y=1.95, w=11.2, size=20, gap=.77):
    for i, item in enumerate(items):
        box(s, x, y+i*gap+.11, .12, .12, BLUE, BLUE, False)
        text(s, item, x+.33, y+i*gap, w-.33, gap-.05, size)


def card(s, x, y, w, h, title, body):
    box(s, x, y, w, h)
    box(s, x+.27, y+.21, .6, .06, BLUE, BLUE, False)
    text(s, title, x+.27, y+.36, w-.54, .55, 22, BLUE, True)
    text(s, body, x+.27, y+1.02, w-.54, h-1.22, 16, INK)


def picture(s, name, x, y, w, h):
    from PIL import Image
    path = (ROOT / name) if '/' in name else (SHOT / name)
    im = Image.open(path)
    ratio = im.width / im.height
    target = w / h
    if ratio > target:
        pw, ph = w, w / ratio
    else:
        ph, pw = h, h * ratio
    s.shapes.add_picture(str(path), Inches(x+(w-pw)/2), Inches(y+(h-ph)/2), width=Inches(pw), height=Inches(ph))


def code(s, value, x, y, w, h):
    shape = box(s, x, y, w, h, NAVY, NAVY)
    frame = shape.text_frame; frame.clear(); frame.word_wrap = False
    frame.margin_left = frame.margin_right = Inches(.28)
    frame.margin_top = Inches(.25)
    for i, line in enumerate(value.split('\n')):
        paragraph = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        paragraph.text = line
        paragraph.font.name = 'DejaVu Sans Mono'
        paragraph.font.size = Pt(15)
        paragraph.font.color.rgb = LIGHT
        paragraph.space_after = Pt(10)
    return shape


s=slide('Інтерактивний навчальний розклад', 'Лабораторна робота №9 · презентація проєкту')
text(s, 'Формування, публікація та перегляд занять в одному застосунку', 1, 2.4, 10.5, 1.1, 27, LIGHT)
box(s, 1, 4.25, 10.7, 1.25, RGBColor(31, 68, 78), RGBColor(31, 68, 78))
text(s, 'Максим Яцків  ·  ІПЗ 21  ·  2026', 1.35, 4.55, 10, .6, 20, WHITE)

s=slide('Проблема та аудиторія', '01 · навіщо потрібен застосунок')
card(s, .95, 2.05, 3.72, 3.3, 'Студенти', 'Потрібно швидко знайти свою групу, дату, номер пари та аудиторію.')
card(s, 4.8, 2.05, 3.72, 3.3, 'Викладачі', 'Потрібно передавати актуальні коментарі до закріплених занять.')
card(s, 8.65, 2.05, 3.72, 3.3, 'Адміністратор', 'Потрібно формувати розклад і запобігати конфліктам ресурсів.')
text(s, 'Розрізнені таблиці та ручні повідомлення ускладнюють пошук змін.', 1, 5.75, 11, .7, 20, MUTED)

s=slide('Рішення: один розклад для трьох ролей', '02 · цінність')
bullets(s, ['Група обирається на стартовій сторінці; заняття показуються за датами й порядком.', 'Адміністратор керує групами, викладачами, аудиторіями та таблицею пар.', 'Викладач коментує власні заняття; студент бачить опубліковане.', 'Тиждень можна перемикати, а розклад експортувати в CSV та календар.'], size=21, gap=1.02)

s=slide('Технологічний стек', '03 · інструменти')
card(s, .95, 2.0, 3.73, 3.2, 'Frontend', 'Jinja-шаблони, HTML, CSS та JavaScript. Адаптивний інтерфейс і дві теми.')
card(s, 4.8, 2.0, 3.73, 3.2, 'Backend', 'Python 3.13, Flask, JSON API v1/v2, рольова авторизація.')
card(s, 8.65, 2.0, 3.73, 3.2, 'Дані й запуск', 'SQLite, Gunicorn/WSGI, PythonAnywhere; Docker Compose для власного сервера.')
text(s, 'SQLite достатньо для одного сервера; Flask зручний для компактного навчального сервісу.', 1, 5.55, 11.4, .8, 18, MUTED)

s=slide('Архітектура системи', '04 · шлях запиту')
for x,w,label in [(1,2.05,'Браузер'),(3.55,2.05,'Flask / WSGI'),(6.1,2.05,'Модулі\nрозкладу'),(8.65,2.55,'SQLite')]:
    box(s,x,2.65,w,1.25,PALE,PALE)
    text(s,label,x+.1,2.91,w-.2,.72,20,BLUE,True,PP_ALIGN.CENTER)
for x in (3.12,5.67,8.22): text(s,'→',x,2.95,.4,.55,25,BLUE,True)
bullets(s,['Flask перевіряє роль, дані форми та CSRF-токен.', 'Сервіс розкладу накладає пари вибраного періоду на базовий тиждень.', 'На сервері працює HTTPS; база та фото зберігаються окремо від коду.'], y=4.35, size=17, gap=.65)

s=slide('Перегляд розкладу', '05 · основний функціонал')
picture(s,'lab09-schedule-desktop.png',.92,1.86,7.85,4.75)
bullets(s,['Вибір групи без додаткової кнопки.', 'Дати й послідовність занять.', 'Пошук, фільтр дня, теми.', 'CSV, iCalendar і друк.'],x=9.0,y=2.1,w=3.35,size=18,gap=.87)

s=slide('Формування розкладу', '06 · адміністрування')
picture(s,'presentation/assets/grid-editor.png',.95,2.0,6.2,4.55)
bullets(s,['Базові щотижневі пари.', 'Таблиця 5 днів × 6 пар на вибраний проміжок дат.', 'Дві підгрупи можуть займатися паралельно.', 'Перевірка зайнятості викладача та аудиторії.'],x=7.35,y=2.0,w=4.95,size=17,gap=1.0)

s=slide('Нові можливості лабораторної №9', '07 · розширення')
bullets(s,['Пошук за предметом, викладачем, аудиторією та коментарем.', 'Фільтр за днем, експорт CSV і режим друку.', 'Копіювання пари й керування публікацією розкладу групи.', 'Поліпшена форма, перевірка вхідних даних і захист CSV.', 'Після випуску: таблиця пар за датами та перемикання тижнів.'],size=20,gap=.84)

s=slide('Структура бази даних', '08 · ключові зв’язки')
for x,y,w,label in [(1.0,2.12,3.0,'groups'),(9.22,2.12,3.0,'users · викладачі'),
                    (1.0,4.7,3.0,'subjects · предмети'),(9.22,4.7,3.0,'classrooms · аудиторії')]:
    box(s,x,y,w,.86,WHITE,BORDER)
    text(s,label,x+.12,y+.16,w-.24,.52,17,BLUE,True,PP_ALIGN.CENTER)
box(s,4.63,3.23,4.0,1.24,PALE,PALE)
text(s,'schedule_entries\nгрупа · день · пара · підгрупа',4.76,3.39,3.75,.94,18,BLUE,True,PP_ALIGN.CENTER)
for x,y,v in [(4.0,2.55,'↘'),(8.72,2.55,'↙'),(4.0,4.75,'↗'),(8.72,4.75,'↖')]:
    text(s,v,x,y,.55,.6,27,BLUE,True)
text(s,'schedule_periods задає дати дії; lesson_comments прив’язаний до заняття.',1.0,6.06,11.3,.6,18,MUTED)

s=slide('JSON API', '09 · приклади запитів')
for i,(route,desc) in enumerate([
 ('GET /api/v2/groups','Список навчальних груп'),
 ('GET /api/v2/groups/1/lessons?week=2027-01-04','Пари групи за тиждень'),
 ('POST /api/v2/session','Вхід і отримання cookie-сесії'),
 ('POST /api/v2/lessons','Створення базової пари адміністратором'),
 ('PUT /api/v2/lessons/1/comment','Коментар свого заняття викладачем')]):
    y=1.88+i*.85; box(s,.95,y,11.4,.68,WHITE,BORDER)
    text(s,route,1.2,y+.13,6.55,.43,16,BLUE,True)
    text(s,desc,7.55,y+.13,4.45,.43,15,INK)
text(s,'Повна схема: docs/openapi.json',1.0,6.48,10,.4,16,MUTED)

s=slide('Технічні виклики та рішення', '10 · вибір підходів')
card(s,.95,2.0,3.72,3.5,'Конфлікти','Унікальні індекси захищають базові пари; перевірка за датами знаходить зайнятого викладача або кімнату.')
card(s,4.8,2.0,3.72,3.5,'Старі дані','Міграція перебудовує таблицю занять зі збереженням ID та коментарів.')
card(s,8.65,2.0,3.72,3.5,'Безпека','Ролі обмежують дії; HTML-форми мають CSRF; паролі зберігаються як хеші.')
text(s,'Таблиця періоду повторюється щотижня в заданих межах — це компактніше за запис кожної дати.',1,5.78,11.3,.8,17,MUTED)

s=slide('Ключовий алгоритм', '11 · приклад технічного рішення')
code(s,'by_slot = {(row["pair_number"], row["subgroup"]): row\n           for row in base_rows}\nfor row in period_rows:\n    pair, subgroup = row["pair_number"], row["subgroup"]\n    by_slot[(pair, subgroup)] = row',.98,2.02,7.12,3.62)
card(s,8.3,2.02,4.02,3.62,'Правило заміни','Ключ містить номер пари й підгрупу. Тому заняття підгруп 1 та 2 можуть діяти одночасно.')
text(s,'Той самий вибір чинних пар використовують сторінка, API та експорт.',1.05,6.05,11.0,.62,18,MUTED)

s=slide('Сценарій живої демонстрації', '12 · що показати на захисті')
bullets(s,['Обрати групу, перейти на інший тиждень і знайти конкретну пару.', 'Показати експорт CSV та iCalendar для вибраного тижня.', 'Увійти адміністратором і відкрити таблицю розкладу.', 'Увійти викладачем і додати коментар до власної пари.', 'Показати повідомлення про конфлікт або некоректні дані.'],size=20,gap=.83)

s=slide('Перевірка та публічний запуск', '13 · готовність')
card(s,.95,2.0,3.72,3.45,'60 тестів','Перевірено ролі, API, підгрупи, міграцію, конфлікти, експорт і резервні копії.')
card(s,4.8,2.0,3.72,3.45,'HTTPS','Сайт працює на PythonAnywhere з окремою робочою SQLite-базою.')
card(s,8.65,2.0,3.72,3.45,'Документація','README, посібник користувача, архітектура, OpenAPI та інструкція розгортання.')
text(s,'natl1x.pythonanywhere.com',1.0,5.86,11,.7,23,BLUE,True)

s=slide('Подальший розвиток', '14 · наступні кроки')
bullets(s,['Окремі винятки для конкретної дати: заміни, скасування, перенесення.', 'Автоматичне підтвердження даних із фото перед імпортом.', 'Сповіщення викладачів і студентів про зміни в розкладі.', 'Метрики швидкості та оптимізація запитів при збільшенні навантаження.'],size=21,gap=1.0)

s=slide('Висновки', '15 · результат')
text(s,'Готовий публічний розклад для студентів, викладачів та адміністратора.',1.05,2.0,11.1,1.1,27,BLUE,True)
bullets(s,['Реалізовано інтерфейс, рольовий доступ, календар, API та табличне формування пар.', 'Практично відпрацьовано Flask, SQLite, тестування, документацію і розгортання.', 'Сайт доступний онлайн; матеріали проєкту збережені в GitHub.'],y=3.25,size=20,gap=.86)
text(s,'Дякую за увагу',1.05,6.25,11,.55,25,BLUE,True)

assert len(P.slides)==16
OUT.parent.mkdir(exist_ok=True)
P.save(OUT)
print(OUT, OUT.stat().st_size, 'bytes')
