# -*- coding: utf-8 -*-
"""
乐高淘宝客比价站 - 轻量版（无数据库）
使用淘宝联盟 API: taobao.tbk.dg.material.optional.upgrade（物料搜索升级版）
"""
import hashlib
import os
import urllib.parse
from datetime import datetime

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

load_dotenv()

APP_KEY = os.getenv("APP_KEY", "").strip()
APP_SECRET = os.getenv("APP_SECRET", "").strip()
ADZONE_ID = os.getenv("ADZONE_ID", "").strip()

API_URL = "https://eco.taobao.com/router/rest"
METHOD = "taobao.tbk.dg.material.optional.upgrade"

app = Flask(__name__)


def _top_sign(params: dict, secret: str) -> str:
    """淘宝开放平台 MD5 签名：参数按 key 升序，拼接 key+value，末尾加 secret，再 MD5 大写。"""
    sorted_keys = sorted(params.keys())
    s = "".join(k + str(params[k]) for k in sorted_keys) + secret
    return hashlib.md5(s.encode("utf-8")).hexdigest().upper()


def _call_taobao_api(biz_params: dict) -> dict:
    """调用淘宝 API（物料搜索升级版），使用 sign_method=md5。"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    public = {
        "method": METHOD,
        "app_key": APP_KEY,
        "sign_method": "md5",
        "timestamp": timestamp,
        "format": "json",
        "v": "2.0",
    }
    all_params = {**public, **biz_params}
    all_params["sign"] = _top_sign(all_params, APP_SECRET)
    resp = requests.post(API_URL, data=all_params, timeout=15)
    return resp.json()


def _extract_price(item: dict) -> float:
    """从单条商品中提取用于排序和比较的“价格”（优先券后价）。"""
    # 升级版/物料接口可能返回：final_promotion_price（分）、zk_final_price（元）、coupon 等
    try:
        # 券后价（分转元）
        v = item.get("final_promotion_price") or item.get("final_promotion_price_pc")
        if v is not None:
            return float(v) / 100.0 if float(v) > 100 else float(v)
    except (TypeError, ValueError):
        pass
    try:
        v = item.get("zk_final_price")
        if v is not None:
            return float(v)
    except (TypeError, ValueError):
        pass
    return 0.0


def _normalize_item(item: dict) -> dict:
    """归一化单条商品，供前端展示。"""
    price = _extract_price(item)
    # 券后价展示：有 final_promotion_price 则用其（转元），否则用 zk_final_price
    after_coupon = None
    try:
        fp = item.get("final_promotion_price") or item.get("final_promotion_price_pc")
        if fp is not None:
            pv = float(fp)
            after_coupon = pv / 100.0 if pv > 100 else pv
    except (TypeError, ValueError):
        pass
    if after_coupon is None:
        try:
            zk = item.get("zk_final_price")
            if zk is not None:
                after_coupon = float(zk)
        except (TypeError, ValueError):
            pass

    coupon_info = item.get("coupon_info") or item.get("coupon_amount")
    coupon_text = ""
    if isinstance(coupon_info, dict):
        coupon_text = coupon_info.get("coupon_desc") or coupon_info.get("coupon_amount") or ""
    elif coupon_info is not None:
        coupon_text = str(coupon_info)

    pict = item.get("pict_url")
    if not pict and item.get("small_images"):
        sm = item["small_images"]
        if isinstance(sm, dict) and sm.get("string"):
            pict = sm["string"][0] if isinstance(sm["string"], list) else sm["string"]
        elif isinstance(sm, list) and sm:
            pict = sm[0] if isinstance(sm[0], str) else sm[0].get("string", [""])[0]
    return {
        "item_id": item.get("item_id") or item.get("num_iid"),
        "title": item.get("title") or "",
        "pict_url": pict or "",
        "shop_title": item.get("shop_title") or item.get("nick") or "店铺",
        "price": round(price, 2),
        "after_coupon_price": round(after_coupon, 2) if after_coupon is not None else None,
        "coupon_desc": coupon_text,
        "url": item.get("url") or item.get("item_url") or item.get("coupon_share_url") or "",
    }


def _fetch_all_pages(query: str, max_pages: int = 5, page_size: int = 100) -> list:
    """多页拉取物料搜索升级版结果，合并为一条列表。"""
    all_items = []
    for page_no in range(1, max_pages + 1):
        biz = {
            "adzone_id": ADZONE_ID,
            "q": query,
            "page_no": page_no,
            "page_size": page_size,
        }
        data = _call_taobao_api(biz)
        res_key = "tbk_dg_material_optional_upgrade_response"
        if res_key not in data:
            err = data.get("error_response", {})
            if err:
                raise RuntimeError(err.get("sub_msg") or err.get("msg") or "API 返回错误")
            break
        body = data[res_key]
        result_list = body.get("result_list") or body.get("result_list_map_data")
        if isinstance(result_list, dict):
            map_data = result_list.get("map_data") or result_list.get("map_data_list")
        else:
            map_data = result_list
        added = 0
        if isinstance(map_data, list):
            all_items.extend(map_data)
            added = len(map_data)
        elif isinstance(map_data, dict):
            inner = map_data.get("map_data") or map_data.get("map_data_list")
            if isinstance(inner, list):
                all_items.extend(inner)
                added = len(inner)
            else:
                all_items.append(map_data)
                added = 1
        total = body.get("total_results", 0)
        if total and len(all_items) >= total:
            break
        if added == 0:
            break
    return all_items


def price_cleaning(items: list) -> list:
    """
    关键价格清洗算法：
    1. 按价格排序
    2. 去掉最贵 5 个、最便宜 5 个（若总数>=10 才执行）
    3. 计算剩余均价，过滤掉低于均价 70% 的异常低价
    4. 按价格升序返回
    """
    if not items:
        return []
    # 每条必须能算出价格
    with_price = [i for i in items if _extract_price(i) > 0]
    with_price.sort(key=_extract_price)
    n = len(with_price)

    if n >= 10:
        # 去掉最贵 5 个、最便宜 5 个
        middle = with_price[5 : n - 5]
    else:
        middle = with_price

    if not middle:
        return with_price

    avg = sum(_extract_price(x) for x in middle) / len(middle)
    threshold = avg * 0.7
    filtered = [x for x in middle if _extract_price(x) >= threshold]
    filtered.sort(key=_extract_price)
    return filtered


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/search", methods=["GET"])
def search():
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify({"ok": False, "error": "请输入乐高套装编号或关键词"}), 400
    if not APP_KEY or not APP_SECRET or not ADZONE_ID:
        return jsonify({"ok": False, "error": "请配置 .env 中的 APP_KEY、APP_SECRET、ADZONE_ID"}), 500

    # 自动前缀「乐高」
    query = "乐高 " + q if not q.startswith("乐高") else q

    try:
        raw_items = _fetch_all_pages(query, max_pages=3, page_size=100)
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 502

    cleaned = price_cleaning(raw_items)
    result = [_normalize_item(it) for it in cleaned]

    return jsonify({"ok": True, "query": query, "items": result})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
