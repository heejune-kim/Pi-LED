"""언론사 공식 RSS 에서 제목만 가져온다. 사이트 크롤링은 하지 않는다."""
import json
import os
import re
import time
from email.utils import parsedate_to_datetime
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from pi_led.info.polling import Poller

MAX_BYTES = 1024 * 1024
MAX_AGE_S = 12 * 3600      # 이보다 오래된 기사는 보여 주지 않는다
_REPLACE = {0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2026: '...', 0xB7: '.', 0x2027: '.'}


def published(text):
    """RSS pubDate 를 epoch 초로. 시간대가 없거나 읽을 수 없으면 None."""
    try:
        when = parsedate_to_datetime(text.strip())
        return None if when.tzinfo is None else when.timestamp()
    except (AttributeError, TypeError, ValueError, IndexError, OverflowError):
        return None


def parse(data):
    """[(발행 epoch, 제목)]. 발행 시각을 모르는 기사는 버린다."""
    if len(data) > MAX_BYTES or b'<!DOCTYPE' in data or b'<!ENTITY' in data:
        raise ValueError('rejected feed')
    entries = []
    for item in ElementTree.fromstring(data).iter('item'):
        title = (item.findtext('title') or '').translate(_REPLACE)
        title = re.sub(r'\s+', ' ', title).strip()[:80]
        when = published(item.findtext('pubDate') or '')
        if title and when is not None:
            entries.append((when, title))
    return entries


def _bigrams(title):
    text = re.sub(r'\[[^\]]*\]|[^0-9A-Za-z\uac00-\ud7a3\u4e00-\u9fff]', '', title)
    return {text[i:i + 2] for i in range(len(text) - 1)} or {text}


def similar(a, b):
    """제목의 글자쌍이 절반 이상 겹치면 같은 기사로 본다."""
    x, y = _bigrams(a), _bigrams(b)
    return 2.0 * len(x & y) / (len(x) + len(y)) >= 0.5


def download(url, timeout=8):
    if not url.startswith('https://'):
        raise ValueError('https only')
    with urlopen(Request(url, headers={'User-Agent': 'pi-led'}), timeout=timeout) as response:
        return response.read(MAX_BYTES + 1)


class Provider(Poller):
    """가져온 기사를 쌓아 두고 새 기사만 더한다. 표시는 반복하며 새 기사를 먼저 보여 준다."""

    name = 'news'
    refresh_s, expire_s = 600, MAX_AGE_S
    per_feed = 30
    keep = 60

    def __init__(self, feeds, downloader=download, clock=time.monotonic, wall=time.time,
                 max_age_s=MAX_AGE_S, store_file=None):
        super().__init__(clock)
        self.feeds, self.downloader = feeds, downloader
        self.wall, self.max_age_s = wall, max_age_s
        self.store_file = store_file
        self.turn = 0
        self.queue = []                  # 아직 한 번도 안 보여 준 새 기사
        stored = self._load()
        if stored:
            self.cache = (self.clock(), stored)

    def fresh(self, when):
        return -600 <= self.wall() - when <= self.max_age_s

    def _load(self):
        try:
            with open(str(self.store_file), encoding='utf-8') as f:
                entries = [(str(s), float(w), str(t)) for s, w, t in json.load(f)]
        except (OSError, TypeError, ValueError):
            return []
        return [e for e in entries if self.fresh(e[1])]

    def _save(self, entries):
        if not self.store_file:
            return
        try:
            tmp = str(self.store_file) + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(entries, f, ensure_ascii=False)
            os.replace(tmp, str(self.store_file))
        except OSError:
            pass                          # 저장 실패는 표시를 막지 않는다

    def fetch_value(self):
        lists, error = [], None
        for feed in self.feeds:           # 한 곳이 실패해도 나머지는 쓴다
            try:
                recent = sorted((e for e in parse(self.downloader(feed['url']))
                                 if self.fresh(e[0])), reverse=True)
                lists.append([(feed['name'], when, title)
                              for when, title in recent[:self.per_feed]])
            except Exception as exc:
                error = exc
        if not lists:
            raise error or ValueError('no feeds')
        store = [e for e in (self.cache[1] if self.cache else []) if self.fresh(e[1])]
        added = []
        for n in range(self.per_feed):    # 매체를 번갈아, 각 매체는 최신부터
            for entries in lists:
                if n < len(entries) and not any(similar(entries[n][2], e[2])
                                                for e in store + added):
                    added.append(entries[n])
        self.queue = (added + [e for e in self.queue if self.fresh(e[1])])[:self.keep]
        merged = sorted(added + store, key=lambda e: e[1], reverse=True)[:self.keep]
        if not merged:
            raise error or ValueError('no recent headlines')
        self._save(merged)
        return merged

    def next_headline(self):
        """(출처, 발행 epoch, 제목). 새 기사 먼저, 그 뒤에는 최신순으로 돌려 보여 준다."""
        while self.queue:
            entry = self.queue.pop(0)
            if self.fresh(entry[1]):
                return entry
        headlines = [h for h in self.value() or [] if self.fresh(h[1])]
        if not headlines:
            return None
        self.turn += 1
        return headlines[(self.turn - 1) % len(headlines)]
