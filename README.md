# 乐高淘宝客比价站（轻量版）

基于淘宝联盟 **物料搜索升级版** API（`taobao.tbk.dg.material.optional.upgrade`）的乐高套装比价页，无数据库。

## 功能

- 输入乐高套装编号（如 `10264`），自动加上「乐高」关键词搜索
- 调用淘宝联盟 API 拉取商品，经**价格清洗**后展示
- 价格清洗：去最高/最低各 5 个，再过滤低于均价 70% 的异常低价，按价格升序
- 前端展示：商品图、标题、店铺、券后价、立即购买（跳转推广链接）

## 环境

- Python 3.8+
- 淘宝联盟推广者账号、应用（获取 AppKey / AppSecret）、推广位（AdzoneId）

## 配置

1. 复制 `.env.example` 为 `.env`
2. 在 `.env` 中填写：
   - `APP_KEY`：应用 AppKey
   - `APP_SECRET`：应用 AppSecret
   - `ADZONE_ID`：推广位 ID（pid 最后一段）

## 安装与运行

```bash
cd lego-affiliate
pip install -r requirements.txt
python app.py
```

浏览器访问：http://127.0.0.1:5000

## 项目结构

```
lego-affiliate/
├── app.py              # Flask 后端 + API 调用 + 价格清洗
├── templates/
│   └── index.html      # 前端页面
├── .env                # 配置（勿提交）
├── .env.example        # 配置示例
├── requirements.txt
└── README.md
```

## API 说明

- 使用接口：`taobao.tbk.dg.material.optional.upgrade`（淘宝客-推广者-物料搜索升级版）
- 签名方式：MD5（参数按 key 升序拼接后加 AppSecret 再 MD5 大写）
- 请求地址：`https://eco.taobao.com/router/rest`
