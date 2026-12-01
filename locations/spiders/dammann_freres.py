import re
from typing import Iterable

from scrapy import Request, Spider
from scrapy.http import Response
from scrapy.selector import Selector

from locations.categories import Categories, apply_category
from locations.hours import CLOSED_FR, DAYS_FR, DELIMITERS_EN, OpeningHours
from locations.items import Feature


class DammannFreresSpider(Spider):
    name = "dammann_freres"
    item_attributes = {"brand": "Dammann Frères", "brand_wikidata": "Q3012927", "name": "Dammann Frères"}
    start_urls = ["https://www.dammann.fr/fr/magasins?ajax=1"]
    phone_prefix_country = {"33": "FR", "39": "IT", "352": "LU", "420": "CZ"}

    def parse(self, response: Response) -> Iterable[Request | Feature]:
        for store in Selector(text=response.json()["stores"]).css(".store-list__item"):
            title = store.css(".store__title::text").get()
            if not title.upper().startswith("DAMMANN"):
                continue
            address = store.css("address.store__address")
            lines = address.css("p")
            phone = store.css(".store__phone::text").get()
            item = Feature(
                ref=store.attrib["data-id"],
                lat=store.attrib["data-lat"],
                lon=store.attrib["data-lng"],
                branch=re.sub(r"^DAMMANN Frères? ", "", title),
                street_address=", ".join(p.xpath("normalize-space()").get() for p in lines[:-1]),
                postcode=lines[-1].css("span::text").get(),
                city=lines[-1].css("span::text")[1].get(),
                phone=phone,
            )
            if phone:
                prefix = phone.lstrip("+").split()[0]
                item["country"] = self.phone_prefix_country.get("33" if prefix.startswith("0") else prefix)
            if url := store.css(".store__url::attr(href)").get():
                item["website"] = response.urljoin(url)
                yield Request(item["website"], callback=self.parse_store, meta={"item": item})
            else:
                apply_category(Categories.SHOP_TEA, item)
                yield item

    def parse_store(self, response: Response) -> Iterable[Feature]:
        item = response.meta["item"]
        oh = OpeningHours()
        for day in response.css("span.store__hours-day"):
            times = day.xpath("following-sibling::span[1]/text()").get()
            times = re.sub(r"(\d{1,2})h(\d{2})\b", r"\1:\2", times)
            times = re.sub(r"(\d{1,2})h\b", r"\1:00", times)
            oh.add_ranges_from_string(
                f"{day.xpath('text()').get()} {times}",
                days=DAYS_FR,
                closed=CLOSED_FR,
                delimiters=DELIMITERS_EN + ["/"],
            )
        item["opening_hours"] = oh
        apply_category(Categories.SHOP_TEA, item)
        yield item
