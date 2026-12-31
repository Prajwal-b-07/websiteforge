from typing import List, Optional
from pydantic import BaseModel


class FAQItem(BaseModel):
    question: str
    answer: str


class PagePlan(BaseModel):
    slug: str
    title: str
    sections: List[str]
    headings: List[str]
    primary_question: str
    keywords: List[str]
    faq_items: List[FAQItem]


class SitemapResponse(BaseModel):
    pages: List[PagePlan]
    total_pages: int
