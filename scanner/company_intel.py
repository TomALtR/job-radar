"""Company Intelligence, Reputation / Scandal ("Phốt") Filter & Scam Shield.

Analyzes company origin, ownership model, business domain, documented employee
review/scandal reputation, and toxic JD red flags (gambling/iGaming, unpaid
probation/OT, salary fines, Saturday workweeks, anonymous agencies), then feeds
penalties into job scoring before ranking.
"""
from __future__ import annotations

import re
import urllib.parse
from typing import Any


# Known verified companies knowledge base
KNOWN_COMPANIES: dict[str, dict[str, Any]] = {
    "saladin": {
        "origin": "🇻🇳 Việt Nam",
        "entity_type": "🏢 Product (Insurtech Startup)",
        "industry": "Insurtech (Bảo hiểm công nghệ)",
        "owner_info": "Sáng lập bởi đội ngũ chuyên gia công nghệ & tài chính VN, hợp tác với các nhà bảo hiểm lớn (Bảo Việt, PVI, PTI)",
        "trust_level": "safe",
        "trust_label": "✅ Doanh nghiệp chính ngạch minh bạch",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Chưa ghi nhận phốt lớn; môi trường startup Insurtech minh bạch"
    },
    "opswat": {
        "origin": "🇺🇸 Mỹ (Trụ sở Florida, VP tại Q.3, TP.HCM)",
        "entity_type": "🏢 Global Product (Cybersecurity)",
        "industry": "An ninh mạng & Bảo mật tệp tin (Cybersecurity)",
        "owner_info": "Tập đoàn bảo mật an ninh mạng hàng đầu của Mỹ thành lập từ 2002",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn bảo mật toàn cầu · Review tích cực",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Đánh giá tốt trên ITviec/Glassdoor: lương thưởng cạnh tranh, phúc lợi Mỹ, văn phòng Q.3 ổn định"
    },
    "fpt": {
        "origin": "🇻🇳 Việt Nam",
        "entity_type": "⚙️ IT Outsourcing & Dịch vụ Phần mềm",
        "industry": "Dịch vụ CNTT & Phần mềm",
        "owner_info": "Tập đoàn công nghệ lớn nhất Việt Nam (FPT Software / FPT Telecom)",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn công nghệ hàng đầu VN (Lưu ý tùy dự án)",
        "reputation_level": "caution",
        "scandal_penalty": -1,
        "review_summary": "Pháp nhân lớn & trả lương đúng hạn; trải nghiệm phụ thuộc nhiều vào từng BU/dự án (có dự án OT cao)"
    },
    "dxc": {
        "origin": "🇺🇸 Mỹ (Chi nhánh DXC Vietnam tại TP.HCM)",
        "entity_type": "⚙️ Global IT Services / Outsourcing",
        "industry": "Dịch vụ CNTT & Chuyển đổi số",
        "owner_info": "Tập đoàn công nghệ Fortune 500 của Mỹ (sáp nhập từ CSC & HPE Enterprise)",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn CNTT toàn cầu · Lưu ý mức lương/vị trí",
        "reputation_level": "caution",
        "scandal_penalty": -2,
        "review_summary": "ITviec/Glassdoor: Quy trình chuẩn, ổn định, OT có trả/nghỉ bù; nhược điểm thường được nêu là lương tăng chậm & VP xa trung tâm"
    },
    "kms": {
        "origin": "🇺🇸 Mỹ / 🇻🇳 Việt Nam",
        "entity_type": "⚙️ IT Services & Product Studio",
        "industry": "Phát triển phần mềm & Dịch vụ QA",
        "owner_info": "Doanh nghiệp công nghệ thành lập năm 2009 tại Atlanta (Mỹ) & TP.HCM",
        "trust_level": "safe",
        "trust_label": "✅ Công ty công nghệ uy tín tại VN",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Thế mạnh QA/Engineering lâu năm tại VN, văn hóa minh bạch, phúc lợi rõ ràng"
    },
    "cybozu": {
        "origin": "🇯🇵 Nhật Bản (Chi nhánh tại Q.1, TP.HCM)",
        "entity_type": "🏢 Product (SaaS / Groupware)",
        "industry": "Phần mềm quản trị doanh nghiệp (Kintone)",
        "owner_info": "Công ty niêm yết trên sàn chứng khoán Tokyo (TSE: 4776)",
        "trust_level": "safe",
        "trust_label": "✅ Doanh nghiệp niêm yết Nhật Bản · Review tốt",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Review tích cực về work-life balance, không ép OT kiểu gia công Nhật truyền thống"
    },
    "amaris": {
        "origin": "🇫🇷 Pháp / 🇨🇭 Thụy Sĩ (Mantu Group)",
        "entity_type": "⚙️ IT Consulting & Services",
        "industry": "Tư vấn công nghệ & Viễn thông",
        "owner_info": "Thuộc tập đoàn tư vấn quốc tế Mantu Group",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn tư vấn quốc tế",
        "reputation_level": "caution",
        "scandal_penalty": -1,
        "review_summary": "Mô hình consulting/outsourcing nên tính ổn định phụ thuộc hợp đồng khách hàng"
    },
    "elisoft": {
        "origin": "🇪🇺 Châu Âu / Belarus (Elinext Alliance)",
        "entity_type": "⚙️ IT Services & Game Testing",
        "industry": "Gia công phần mềm & Game Testing",
        "owner_info": "Thuộc liên minh phần mềm Elinext Alliance có trụ sở châu Âu và văn phòng tại TP.HCM",
        "trust_level": "safe",
        "trust_label": "✅ Đối tác công nghệ có pháp nhân rõ ràng · Lưu ý review cũ",
        "reputation_level": "caution",
        "scandal_penalty": -2,
        "review_summary": "ITviec/Indeed ~3.7–4.0/5, trả lương đúng hạn, ít OT; một số review cũ phản ánh áp lực từ quản lý cấp trên & lộ trình tăng trưởng vừa phải"
    },
    "hcltech": {
        "origin": "🇮🇳 Ấn Độ (Tập đoàn HCLTech toàn cầu)",
        "entity_type": "⚙️ Global IT Services",
        "industry": "Phần mềm nhúng & Kỹ thuật số",
        "owner_info": "Tập đoàn công nghệ top đầu Ấn Độ với hơn 220,000 nhân sự toàn cầu",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn đa quốc gia · Lưu ý rủi ro cắt giảm theo dự án",
        "reputation_level": "caution",
        "scandal_penalty": -2,
        "review_summary": "Cộng đồng/ITviec đánh giá tùy dự án: quy mô lớn, lương đúng hạn nhưng có tình trạng cắt giảm/luân chuyển nhân sự khi dự án outsourcing kết thúc"
    },
    "eurofins": {
        "origin": "🇱🇺 Luxembourg / 🇫🇷 Pháp",
        "entity_type": "🏢 Enterprise IT Delivery Center",
        "industry": "Công nghệ kiểm nghiệm sinh học & Y tế",
        "owner_info": "Tập đoàn kiểm nghiệm phân tích hàng đầu thế giới niêm yết Euronext Paris",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn khoa học đời sống toàn cầu",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Môi trường doanh nghiệp ổn định, tuân thủ quy trình và pháp luật lao động tốt"
    },
    "pinterest": {
        "origin": "🇺🇸 Mỹ (Trụ sở San Francisco, California)",
        "entity_type": "🏢 Global Product (Mạng xã hội)",
        "industry": "Nền tảng mạng xã hội & Quảng cáo",
        "owner_info": "Công ty công nghệ đại chúng niêm yết NYSE (PINS)",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn công nghệ Big Tech Mỹ",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Công ty niêm yết NYSE, chế độ đãi ngộ và minh bạch chuẩn Big Tech Mỹ"
    },
    "ibm": {
        "origin": "🇺🇸 Mỹ",
        "entity_type": "🏢 Global Product & Enterprise Cloud",
        "industry": "Công nghệ đám mây & Phần mềm doanh nghiệp",
        "owner_info": "Tập đoàn công nghệ lịch sử lâu đời của Mỹ",
        "trust_level": "safe",
        "trust_label": "✅ Doanh nghiệp công nghệ hàng đầu thế giới",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Thương hiệu lớn, quy trình chuẩn; cấu trúc nhiều tầng có thể chậm hơn startup"
    },
    "testlio": {
        "origin": "🇺🇸 Mỹ / 🇪🇪 Estonia",
        "entity_type": "🏢 QA Platform (Crowdsourced Testing)",
        "industry": "Nền tảng thử nghiệm phần mềm toàn cầu",
        "owner_info": "Startup kiểm thử hàng đầu thế giới có trụ sở tại Austin & Tallinn",
        "trust_level": "safe",
        "trust_label": "✅ Nền tảng kiểm thử quốc tế",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Nền tảng QA remote uy tín, thanh toán minh bạch cho freelancer/QA"
    },
    "kredivo": {
        "origin": "🇮🇩 Indonesia / 🇸🇬 Singapore",
        "entity_type": "🏢 Product (FinTech / BNPL)",
        "industry": "Công nghệ tài chính & Tín dụng số",
        "owner_info": "Fintech hàng đầu Đông Nam Á, đơn vị vận hành Kredivo Mua trước trả sau",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn FinTech Đông Nam Á",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Công ty FinTech sản phẩm riêng, văn hóa kỹ thuật tương đối tốt"
    },
    "saigon technology": {
        "origin": "🇻🇳 Việt Nam (Trụ sở TP.HCM & Đà Nẵng)",
        "entity_type": "⚙️ IT Outsourcing (Agile Software Development)",
        "industry": "Dịch vụ phát triển phần mềm cho khách hàng Âu, Mỹ, Úc",
        "owner_info": "Công ty xuất khẩu phần mềm uy tín tại Việt Nam thành lập năm 2012",
        "trust_level": "safe",
        "trust_label": "✅ Công ty phần mềm uy tín tại VN",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Review khá tích cực trong nhóm outsourcing tại TP.HCM, chưa ghi nhận phốt nợ lương"
    },
    "tps software": {
        "origin": "🇻🇳 Việt Nam (Trụ sở Q.Tân Bình, TP.HCM)",
        "entity_type": "⚙️ IT Outsourcing & Software Services",
        "industry": "Dịch vụ phát triển phần mềm",
        "owner_info": "Doanh nghiệp gia công phần mềm thành lập năm 2016",
        "trust_level": "safe",
        "trust_label": "✅ Doanh nghiệp phần mềm chính ngạch VN",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Doanh nghiệp gia công chính ngạch, quy mô vừa tại Tân Bình"
    },
    "telnyx": {
        "origin": "🇺🇸 Mỹ (Global Remote / APAC)",
        "entity_type": "🏢 Global Product (Telecom / VoIP / Cloud)",
        "industry": "Viễn thông đám mây, SIP/VoIP & Mạng toàn cầu",
        "owner_info": "Công ty công nghệ viễn thông & network của Mỹ (trụ sở Chicago)",
        "trust_level": "safe",
        "trust_label": "✅ Công ty Product Viễn thông Mỹ · Review sạch",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Công ty Mỹ remote-first, sản phẩm VoIP/Network chuẩn quốc tế, không ghi nhận phốt lớn",
        "is_foreign": True
    },
    "safetrust": {
        "origin": "🇺🇸 Mỹ (VP tại TP.HCM)",
        "entity_type": "🏢 Global Product (Cybersecurity / Identity)",
        "industry": "An ninh truy cập & IoT/Firmware Identity",
        "owner_info": "Công ty bảo mật định danh số của Mỹ (trụ sở California)",
        "trust_level": "safe",
        "trust_label": "✅ Công ty Product Bảo mật Mỹ · Review sạch",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Công ty Product Mỹ, đội ngũ nhỏ gọn chuyên sâu về security/hardware, không ghi nhận phốt",
        "is_foreign": True
    },
    "topicus": {
        "origin": "🇳🇱 Hà Lan (Topicus Vietnam)",
        "entity_type": "🏢 European Software Group",
        "industry": "Phần mềm tài chính, y tế & giáo dục",
        "owner_info": "Tập đoàn phần mềm niêm yết châu Âu (TSXV: TOI, Hà Lan)",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn Châu Âu · Review rất tốt (Top IT)",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Đánh giá cao trên ITviec/Glassdoor về work-life balance, ít OT, bảo hiểm & phúc lợi châu Âu minh bạch",
        "is_foreign": True
    },
    "smg swiss": {
        "origin": "🇨🇭 Thụy Sĩ (Engineering Hub TP.HCM)",
        "entity_type": "🏢 European Product (Marketplace)",
        "industry": "Nền tảng thương mại điện tử & Marketplace",
        "owner_info": "Tập đoàn công nghệ marketplace lớn nhất Thụy Sĩ",
        "trust_level": "safe",
        "trust_label": "✅ Công ty Product Thụy Sĩ · Review rất tốt",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Được đánh giá cao (Best IT Companies / Great Place to Work): không OT ép buộc, đóng BHXH full lương, môi trường cởi mở",
        "is_foreign": True
    },
    "assa abloy": {
        "origin": "🇸🇪 Thụy Điển (Tập đoàn toàn cầu)",
        "entity_type": "🏢 Global Enterprise Tech & Hardware",
        "industry": "Giải pháp khóa thông minh & Access Control",
        "owner_info": "Tập đoàn công nghiệp công nghệ đa quốc gia của Thụy Điển",
        "trust_level": "warning",
        "trust_label": "⚠️ Tập đoàn Thụy Điển · Review nội bộ trái chiều",
        "reputation_level": "warning",
        "scandal_penalty": -5,
        "review_summary": "Glassdoor/Indeed: Lương & phúc lợi tập đoàn ổn định, nhưng nhiều review tiêu cực về quản trị nội bộ/văn hóa gia đình & ma sát sau sáp nhập với Häfele VN",
        "is_foreign": True
    },
    "bbv": {
        "origin": "🇨🇭 Thụy Sĩ (bbv Vietnam)",
        "entity_type": "⚙️ European IT Consulting & Engineering",
        "industry": "Tư vấn & Phát triển phần mềm chuẩn Thụy Sĩ",
        "owner_info": "Công ty phần mềm trụ sở tại Thụy Sĩ (có chi nhánh tại TP.HCM)",
        "trust_level": "safe",
        "trust_label": "✅ Công ty Thụy Sĩ · Review rất tốt (ITviec Top)",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Review cực tốt trên ITviec (Best IT Companies): hầu như không OT, work-life balance cao, đồng nghiệp thân thiện",
        "is_foreign": True
    },
    "orange logic": {
        "origin": "🇺🇸 Mỹ / 🇫🇷 Pháp",
        "entity_type": "🏢 Global SaaS Product (Enterprise DAM)",
        "industry": "Phần mềm quản lý tài sản số doanh nghiệp",
        "owner_info": "Công ty SaaS của Mỹ/Pháp (có đội ngũ kỹ thuật tại TP.HCM)",
        "trust_level": "safe",
        "trust_label": "✅ Công ty SaaS Mỹ/Pháp · Review kỹ thuật tốt",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Review kỹ thuật cao, tài chính ổn định, không ghi nhận sa thải hàng loạt hay nợ lương; kỳ vọng chất lượng code cao",
        "is_foreign": True
    },
    "simpson strong-tie": {
        "origin": "🇺🇸 Mỹ (VP Engineering tại TP.HCM)",
        "entity_type": "🏢 US Enterprise Engineering & Software",
        "industry": "Phần mềm CAD/kỹ thuật xây dựng",
        "owner_info": "Tập đoàn niêm yết NYSE của Mỹ (SSD)",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn Mỹ · Review tốt (~4.0/5, BHXH full lương)",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Review ~4.0/5: đóng BHXH 100% lương từ thử việc, ổn định lâu dài, có cơ hội onsite Mỹ; nhược điểm là quy trình phối hợp global hơi chậm",
        "is_foreign": True
    },
    "sonion": {
        "origin": "🇩🇰 Đan Mạch / 🇳🇱 Hà Lan",
        "entity_type": "🏢 European High-Tech Manufacturing",
        "industry": "Công nghệ âm thanh vi mô & Phần cứng",
        "owner_info": "Tập đoàn công nghệ Đan Mạch/Hà Lan (nhà máy tại Q.9 TP.HCM)",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn Châu Âu · Lưu ý OT mùa cao điểm",
        "reputation_level": "caution",
        "scandal_penalty": -2,
        "review_summary": "Review: Môi trường châu Âu, cơm trưa/phúc lợi tốt, nhưng tăng lương chậm ở một số bộ phận & có OT vào mùa cao điểm sản xuất",
        "is_foreign": True
    },
    "savills": {
        "origin": "🇬🇧 Anh (UK)",
        "entity_type": "🏢 Global Real Estate Tech & Services",
        "industry": "Bất động sản & Công nghệ PropTech",
        "owner_info": "Tập đoàn đa quốc gia niêm yết London Stock Exchange (SVS)",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn Anh Quốc",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Tập đoàn niêm yết tại Anh, môi trường doanh nghiệp chuẩn mực",
        "is_foreign": True
    },
    "isb vietnam": {
        "origin": "🇯🇵 Nhật Bản (IVC - TP.HCM)",
        "entity_type": "⚙️ Japanese IT Outsourcing",
        "industry": "Phát triển phần mềm cho thị trường Nhật",
        "owner_info": "Công ty con của tập đoàn ISB Corp (Nhật Bản)",
        "trust_level": "safe",
        "trust_label": "✅ Công ty Nhật Bản · Lưu ý tần suất OT theo dự án",
        "reputation_level": "caution",
        "scandal_penalty": -2,
        "review_summary": "Phúc lợi tốt (16 ngày phép, phụ cấp, OT trả đầy đủ), văn hóa kỷ luật Nhật Bản nhưng có tần suất OT cao theo đợt giao hàng",
        "is_foreign": True
    },
    "nexon": {
        "origin": "🇰🇷 Hàn Quốc / 🇯🇵 Nhật Bản",
        "entity_type": "🏢 Global Game Studio",
        "industry": "Game Online & Platform (Nexon Group)",
        "owner_info": "Tập đoàn game lớn của Hàn Quốc / Nhật Bản",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn Game Hàn/Nhật",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Studio của tập đoàn Nexon, phúc lợi ổn định, môi trường game chính ngạch",
        "is_foreign": True
    },
    "akzonobel": {
        "origin": "🇳🇱 Hà Lan",
        "entity_type": "🏢 European Multinational",
        "industry": "Tập đoàn hóa chất & vật liệu toàn cầu",
        "owner_info": "Tập đoàn đa quốc gia Hà Lan (niêm yết Euronext Amsterdam)",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn Đa quốc gia Hà Lan",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Tập đoàn đa quốc gia lâu đời, tuân thủ chặt chẽ quy chuẩn lao động",
        "is_foreign": True
    },
    "motorola": {
        "origin": "🇺🇸 Mỹ (VP tại TP.HCM)",
        "entity_type": "🏢 Global Product (Telecom & Public Safety)",
        "industry": "Viễn thông, MLOps & An ninh công cộng",
        "owner_info": "Tập đoàn công nghệ Mỹ (niêm yết NYSE: MSI)",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn Công nghệ Mỹ",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Tập đoàn niêm yết NYSE, chế độ chuẩn Mỹ & sản phẩm viễn thông/an ninh chính ngạch",
        "is_foreign": True
    },
    "netcompany": {
        "origin": "🇩🇰 Đan Mạch (VP tại TP.HCM)",
        "entity_type": "⚙️ European IT Consulting & GovTech",
        "industry": "Dịch vụ CNTT & Nền tảng số doanh nghiệp",
        "owner_info": "Tập đoàn CNTT niêm yết tại Đan Mạch",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn CNTT Đan Mạch",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Môi trường kỹ thuật châu Âu chuyên nghiệp, ít review tiêu cực",
        "is_foreign": True
    },
    "bosch": {
        "origin": "🇩🇪 Đức (Bosch Global Software VN)",
        "entity_type": "🏢 Global Engineering & Automotive Tech",
        "industry": "Phần mềm nhúng, Automotive & IoT",
        "owner_info": "Tập đoàn công nghệ hàng đầu của Đức",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn Công nghệ Đức · Review tốt",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Quy mô lớn, quy trình bài bản, bảo hiểm & phúc lợi cao; tăng lương theo khung tập đoàn",
        "is_foreign": True
    },
    "nab": {
        "origin": "🇦🇺 Úc (NAB Innovation Centre VN)",
        "entity_type": "🏢 Global Banking Tech Hub",
        "industry": "Công nghệ ngân hàng số (National Australia Bank)",
        "owner_info": "Trung tâm công nghệ của Ngân hàng Quốc gia Úc tại VN",
        "trust_level": "safe",
        "trust_label": "✅ Tech Hub Ngân hàng Úc · Review rất tốt",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Review rất tốt về đãi ngộ, bảo hiểm full lương & văn hóa Úc minh bạch",
        "is_foreign": True
    },
    "murex": {
        "origin": "🇫🇷 Pháp (VP tại TP.HCM)",
        "entity_type": "🏢 Global FinTech Product",
        "industry": "Phần mềm thị trường vốn & tài chính",
        "owner_info": "Công ty phần mềm tài chính hàng đầu của Pháp",
        "trust_level": "safe",
        "trust_label": "✅ Công ty FinTech Pháp · Review tốt",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Công ty sản phẩm tài chính Pháp uy tín, đãi ngộ cao cho kỹ sư",
        "is_foreign": True
    },
    "manpower": {
        "origin": "🇺🇸 Mỹ (ManpowerGroup)",
        "entity_type": "🕵️ Tuyển dụng / Staffing Đa quốc gia",
        "industry": "Dịch vụ nhân sự & Outsourcing",
        "owner_info": "Tập đoàn nhân sự toàn cầu của Mỹ (NYSE: MAN)",
        "trust_level": "safe",
        "trust_label": "✅ Tập đoàn Nhân sự Mỹ · Lưu ý hợp đồng qua bên thứ 3",
        "reputation_level": "caution",
        "scandal_penalty": -2,
        "review_summary": "Pháp nhân uy tín nhưng vị trí thường là hợp đồng nhân sự thuê ngoài (payroll/secondment) cho khách hàng cuối — cần hỏi rõ chế độ",
        "is_foreign": True
    },
    "motorist": {
        "origin": "🇸🇬 Singapore",
        "entity_type": "🏢 SEA AutoTech Startup",
        "industry": "Nền tảng AutoConcierge ô tô",
        "owner_info": "Startup công nghệ ô tô trụ sở tại Singapore",
        "trust_level": "safe",
        "trust_label": "✅ Công ty Công nghệ Singapore",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Startup Singapore chính ngạch, chưa ghi nhận phốt lớn",
        "is_foreign": True
    },
    "kanaan": {
        "origin": "🇰🇷 Hàn Quốc (Kanaan Vietnam)",
        "entity_type": "🏢 Korean Manufacturing / Enterprise",
        "industry": "Sản xuất & CNTT doanh nghiệp",
        "owner_info": "Doanh nghiệp có vốn Hàn Quốc hoạt động tại Việt Nam",
        "trust_level": "safe",
        "trust_label": "✅ Doanh nghiệp Hàn Quốc",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Doanh nghiệp sản xuất vốn Hàn Quốc tại VN, chưa ghi nhận phốt lớn",
        "is_foreign": True
    },
    "hd saison": {
        "origin": "🇻🇳 Việt Nam / 🇯🇵 Nhật (LD HDBank & Credit Saison)",
        "entity_type": "🏦 Tài chính tiêu dùng (Consumer Finance)",
        "industry": "Tài chính tiêu dùng & Tín dụng",
        "owner_info": "Công ty tài chính liên doanh giữa HDBank (VN) và Credit Saison (Nhật Bản)",
        "trust_level": "warning",
        "trust_label": "⚠️ Tài chính tiêu dùng · Review ~2.8–3.5/5 (KPI & Thưởng/Phạt)",
        "reputation_level": "warning",
        "scandal_penalty": -5,
        "review_summary": "ReviewCongTy (60+ reviews, ~2.8–3.5/5): Áp lực KPI cao, nhiều phản ánh tranh cãi về cách tính thưởng/hoa hồng & trừ KPI (khối kinh doanh nặng hơn IT)",
        "is_foreign": False
    },
    "vietnam international bank": {
        "origin": "🇻🇳 Việt Nam (VIB)",
        "entity_type": "🏦 Ngân hàng Thương mại Cổ phần",
        "industry": "Ngân hàng & Công nghệ tài chính (Banking)",
        "owner_info": "Ngân hàng TMCP Quốc tế Việt Nam (niêm yết HOSE: VIB)",
        "trust_level": "safe",
        "trust_label": "✅ Ngân hàng TMCP lớn · Lưu ý quy trình & áp lực KPI",
        "reputation_level": "caution",
        "scandal_penalty": -2,
        "review_summary": "Đãi ngộ/ESOP khá tốt trong khối ngân hàng; nhược điểm thường gặp là áp lực KPI cao và quy trình phê duyệt hành chính đặc thù ngân hàng",
        "is_foreign": False
    },
    "athena studio": {
        "origin": "🇻🇳 Việt Nam (TP.HCM)",
        "entity_type": "🎮 Game & AI Product Studio",
        "industry": "Phát triển Game Mobile & Ứng dụng AI",
        "owner_info": "Studio game mobile Việt Nam phát hành toàn cầu",
        "trust_level": "safe",
        "trust_label": "✅ Studio Game chính ngạch VN",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Môi trường trẻ, phúc lợi tốt, không ghi nhận phốt lớn; có thể bận rộn theo nhịp launch sản phẩm",
        "is_foreign": False
    }
}

# Verified global product / remote-first companies scraped directly via Greenhouse & Ashby ATS
_GLOBAL_ATS_CATALOG: list[tuple[str, str, str]] = [
    ("cloudflare", "🇺🇸 Mỹ (Global Remote)", "Cloudflare — Edge Network, CDN & Security toàn cầu (NYSE: NET)"),
    ("gitlab", "🇺🇸 Mỹ (100% Remote-First)", "GitLab — Nền tảng DevSecOps toàn cầu niêm yết NASDAQ (GTLB)"),
    ("canonical", "🇬🇧 Anh (100% Remote-First)", "Canonical — Đơn vị phát triển Ubuntu Linux & hạ tầng đám mây"),
    ("datadog", "🇺🇸 Mỹ", "Datadog — Nền tảng Observability & Security Cloud (NASDAQ: DDOG)"),
    ("elastic", "🇳🇱 Hà Lan / 🇺🇸 Mỹ (Distributed)", "Elastic — Công ty tìm kiếm & bảo mật dữ liệu (NYSE: ESTC)"),
    ("twilio", "🇺🇸 Mỹ", "Twilio — Nền tảng API Viễn thông & Cloud Messaging (NYSE: TWLO)"),
    ("vonage", "🇺🇸 Mỹ / 🇸🇪 Ericsson", "Vonage — Hạ tầng API Viễn thông & VoIP toàn cầu"),
    ("bandwidth", "🇺🇸 Mỹ", "Bandwidth — Nền tảng Cloud Communications & Voice/Messaging (NASDAQ: BAND)"),
    ("fastly", "🇺🇸 Mỹ", "Fastly — Edge Cloud & Bảo mật web toàn cầu (NYSE: FSLY)"),
    ("tailscale", "🇨🇦 Canada (Remote-First)", "Tailscale — Mạng Mesh VPN Zero-Trust chuẩn WireGuard"),
    ("zscaler", "🇺🇸 Mỹ", "Zscaler — Tập đoàn Zero-Trust Cloud Security (NASDAQ: ZS)"),
    ("okta", "🇺🇸 Mỹ", "Okta — Nền tảng Identity & Access Management (NASDAQ: OKTA)"),
    ("bitwarden", "🇺🇸 Mỹ (Remote-First)", "Bitwarden — Trình quản lý mật khẩu mã nguồn mở uy tín"),
    ("proton", "🇨🇭 Thụy Sĩ", "Proton — Hệ sinh thái Email/VPN mã hóa chuẩn Thụy Sĩ"),
    ("mongodb", "🇺🇸 Mỹ", "MongoDB — Hệ quản trị cơ sở dữ liệu NoSQL toàn cầu (NASDAQ: MDB)"),
    ("cockroachlabs", "🇺🇸 Mỹ", "Cockroach Labs — Distributed SQL Database (CockroachDB)"),
    ("saucelabs", "🇺🇸 Mỹ", "Sauce Labs — Nền tảng Test Automation & Continuous Testing"),
    ("stripe", "🇺🇸 Mỹ / 🇮🇪 Ireland", "Stripe — Hạ tầng thanh toán toàn cầu"),
    ("vercel", "🇺🇸 Mỹ (Remote-First)", "Vercel — Nền tảng Frontend Cloud & Next.js"),
    ("netlify", "🇺🇸 Mỹ (Remote-First)", "Netlify — Nền tảng Web Cloud & Edge Deployment"),
    ("wise", "🇬🇧 Anh (UK)", "Wise — Tập đoàn FinTech chuyển tiền quốc tế niêm yết LSE"),
    ("adyen", "🇳🇱 Hà Lan", "Adyen — Tập đoàn hạ tầng thanh toán toàn cầu niêm yết Euronext"),
    ("coinbase", "🇺🇸 Mỹ (Remote-First)", "Coinbase — Sàn giao dịch tài sản số niêm yết NASDAQ (COIN)"),
    ("figma", "🇺🇸 Mỹ", "Figma — Nền tảng thiết kế sản phẩm trực tuyến"),
    ("airtable", "🇺🇸 Mỹ", "Airtable — Nền tảng Low-code & Quản lý dữ liệu doanh nghiệp"),
    ("discord", "🇺🇸 Mỹ", "Discord — Nền tảng giao tiếp cộng đồng & gaming toàn cầu"),
    ("roblox", "🇺🇸 Mỹ", "Roblox — Nền tảng game & thế giới ảo niêm yết NYSE (RBLX)"),
    ("epic games", "🇺🇸 Mỹ", "Epic Games — Nhà phát triển Unreal Engine & Fortnite"),
    ("riot games", "🇺🇸 Mỹ", "Riot Games — Nhà phát triển League of Legends & Valorant"),
    ("supabase", "🇸🇬 Singapore / 🇺🇸 Mỹ (Remote-First)", "Supabase — Nền tảng Open-Source Postgres Backend"),
    ("linear", "🇺🇸 Mỹ (Remote-First)", "Linear — Công cụ quản lý sản phẩm & issue tracking hiệu năng cao"),
    ("zapier", "🇺🇸 Mỹ (100% Remote-First)", "Zapier — Nền tảng tự động hóa workflow SaaS toàn cầu"),
    ("posthog", "🇬🇧 Anh / 🇺🇸 Mỹ (Remote-First)", "PostHog — Nền tảng Product Analytics & Feature Flags"),
    ("sentry", "🇺🇸 Mỹ", "Sentry — Nền tảng Error Tracking & Performance Monitoring"),
    ("vanta", "🇺🇸 Mỹ", "Vanta — Nền tảng tự động hóa Compliance & Security"),
    ("replit", "🇺🇸 Mỹ", "Replit — Nền tảng Cloud IDE & AI Coding"),
    ("elevenlabs", "🇬🇧 Anh / 🇺🇸 Mỹ (Remote-First)", "ElevenLabs — Công ty AI Audio & Voice Synthesis hàng đầu"),
    ("perplexity", "🇺🇸 Mỹ", "Perplexity AI — Công cụ tìm kiếm & Answer Engine AI"),
    ("notion", "🇺🇸 Mỹ", "Notion — Nền tảng Workspace & Knowledge Base toàn cầu"),
    ("snyk", "🇬🇧 Anh / 🇺🇸 Mỹ", "Snyk — Nền tảng Developer Security & DevSecOps"),
]

for _slug, _origin, _desc in _GLOBAL_ATS_CATALOG:
    KNOWN_COMPANIES.setdefault(_slug, {
        "origin": _origin,
        "entity_type": "🏢 Global Product (Direct Career Page)",
        "industry": "Global Tech / SaaS / Security / Telecom",
        "owner_info": _desc,
        "trust_level": "safe",
        "trust_label": "✅ Công ty Product Quốc tế · Tuyển trực tiếp không qua trung gian",
        "reputation_level": "clean",
        "scandal_penalty": 0,
        "review_summary": "Công ty công nghệ quốc tế uy tín, mở tuyển trực tiếp trên trang Career (Greenhouse/Ashby), quy trình minh bạch",
        "is_foreign": True,
    })

# Gambling & suspicious betting keywords
GAMBLING_KEYWORDS = [
    r"\bgambling\b", r"\bcasino\b", r"\bbetting\b", r"\bigaming\b", r"\bsportsbook\b",
    r"\bgame\s*bài\b", r"\bgame\s*bai\b", r"\bđổi\s*thưởng\b", r"\bdoi\s*thuong\b",
    r"\bnổ\s*hũ\b", r"\bno\s*hu\b", r"\bbaccarat\b", r"\broulette\b", r"\bpoker\b",
    r"\blive\s*dealer\b", r"\bslot\s*game\b", r"\bcá\s*cược\b", r"\bca\s*cuoc\b",
    r"\bkèo\s*bóng\b", r"\bkeo\s*bong\b", r"\bnhà\s*cái\b", r"\bnha\s*cai\b",
    r"\btài\s*xỉu\b", r"\btai\s*xiu\b", r"\blô\s*đề\b", r"\blo\s*de\b",
    r"\bbinary\s*option\b", r"\bquyền\s*chọn\s*nhị\s*phân\b"
]

GAMBLING_RE = re.compile("|".join(GAMBLING_KEYWORDS), re.I)

# Offshore gambling / scam hotspots
OFFSHORE_HUBS = [
    (r"\b(makati|pasay|alabang|taguig)\b", "Vùng trung tâm iGaming/Cá cược tại Philippines (Makati/Pasay)"),
    (r"\b(bavet|poipet|sihanoukville|krong\s*preah\s*sihanouk)\b", "Đặc khu Casino / Cờ bạc tại Campuchia"),
    (r"\b(malta|curacao|curaçao|gibraltar|isle\s*of\s*man)\b", "Khu vực cấp giấy phép cờ bạc trực tuyến (iGaming Offshore)"),
    (r"\b(cyprus|belize|vanuatu)\b", "Khu vực đăng ký sàn cược / ngoại hối ngoài khơi"),
]

# Anonymous / Headhunter keywords
ANONYMOUS_PATTERNS = [
    r"\bclient\b", r"\bkhách\s*hàng\b", r"\bẩn\s*danh\b", r"\bconfidential\b",
    r"\btuyển\s*dụng\s*nhân\s*sự\b", r"\bheadhunter\b", r"\bviệc\s*ơi\b",
    r"\brecruitment\b", r"\bconsulting\s*client\b", r"\bn/?a\b"
]
ANONYMOUS_RE = re.compile("|".join(ANONYMOUS_PATTERNS), re.I)

# Toxic contract / labor-law / workplace red-flag patterns scanned in JD & company text
JD_RED_FLAG_PATTERNS: list[tuple[re.Pattern[str], int, str, str]] = [
    (
        re.compile(r"(đặt\s*cọc|giữ\s*bằng|giam\s*lương|nợ\s*lương|chậm\s*lương|quỵt\s*lương)", re.I),
        -12,
        "danger",
        "🚨 Red Flag Nghiêm trọng: Dấu hiệu đặt cọc / giữ bằng / chậm-nợ lương",
    ),
    (
        re.compile(r"(thử\s*việc\s*không\s*lương|unpaid\s*probation|không\s*lương\s*thử\s*việc|lương\s*thử\s*việc\s*(50|60|70|75|80)\s*%)", re.I),
        -10,
        "danger",
        "🚨 Red Flag Hợp đồng: Thử việc không lương hoặc dưới mức 85% luật định",
    ),
    (
        re.compile(r"(không\s*đóng\s*(bhxh|bảo\s*hiểm)|trốn\s*bhxh|tự\s*túc\s*bhxh)", re.I),
        -10,
        "danger",
        "🚨 Red Flag Phúc lợi: Không đóng BHXH theo quy định",
    ),
    (
        re.compile(r"(phạt\s*(đi\s*trễ|tiền|kpi|lương)|trừ\s*lương|trừ\s*kpi|cắt\s*thưởng)", re.I),
        -5,
        "warning",
        "⚠️ Red Flag Thưởng/Phạt: Đề cập cơ chế phạt tiền hoặc trừ lương/KPI",
    ),
    (
        re.compile(r"(làm\s*(việc\s*)?(cả\s*)?thứ\s*7|thứ\s*hai\s*[-–đến]+\s*thứ\s*bảy|t2\s*[-–]\s*t7|mon\s*[-–]\s*sat|6\s*days?\s*(a|per|/)\s*week|sáng\s*thứ\s*7)", re.I),
        -5,
        "warning",
        "⚠️ Lịch làm việc: Làm việc Thứ 7 / 6 ngày/tuần (Work-Life Balance thấp)",
    ),
    (
        re.compile(r"(ot\s*không\s*lương|unpaid\s*overtime|tăng\s*ca\s*không\s*lương|sẵn\s*sàng\s*ot\s*thường\s*xuyên)", re.I),
        -5,
        "warning",
        "⚠️ Cảnh báo OT: Dấu hiệu OT không lương hoặc yêu cầu tăng ca thường xuyên",
    ),
]


class CompanyIntelAnalyzer:
    """Analyzes and generates intelligence metadata for job companies."""

    def __init__(self):
        pass

    def clean_company_name(self, name: str) -> str:
        """Strips legal wrappers, secondary branding, pipes, and hyphens to get clean search term."""
        if not name:
            return ""
        # Split out taglines, slogans or sub-brands separated by |, (, or ' - '
        primary = re.split(r"[\|\(]|\s+[\-\–]\s+", name)[0].strip()
        clean = re.sub(
            r"(?i)\b(công ty|tnhh|cổ phần|cp|jsc|ltd|llc|inc|corp|corporation|pte|co\.|the rep\. office of|the ref\. office of|the representative office of|chi nhánh)\b",
            " ",
            primary,
        )
        clean = re.sub(r"[\|\(\)\-\:\,\.]", " ", clean)
        clean = re.sub(r"\s+", " ", clean).strip()
        return clean or name.strip()

    def _scan_red_flags(self, company: str, full_text: str) -> tuple[bool, bool, list[str], int, str]:
        """Scans for gambling/iGaming, anonymous headhunters, and toxic JD red flags."""
        comp_lower = company.lower()
        risk_tags: list[str] = []
        is_gambling = False
        jd_severity = "none"  # none | warning | danger
        scandal_penalty = 0

        # Direct gambling keywords in description or title
        gambling_matches = GAMBLING_RE.findall(full_text)
        if gambling_matches:
            is_gambling = True
            unique_hits = sorted(list({m.lower() for m in gambling_matches}))
            risk_tags.append(f"🚨 Dấu hiệu Cờ bạc / iGaming: Tìm thấy từ khóa ({', '.join(unique_hits[:3])})")
            scandal_penalty -= 15
            jd_severity = "danger"

        # Offshore gambling hotspots
        for rx, hub_desc in OFFSHORE_HUBS:
            if re.search(rx, full_text, re.I):
                risk_tags.append(f"⚠️ Địa điểm nhạy cảm: {hub_desc}")
                if "philippines" in hub_desc.lower() or "campuchia" in hub_desc.lower():
                    if not is_gambling:
                        scandal_penalty -= 12
                    is_gambling = True
                    jd_severity = "danger"
                elif jd_severity == "none":
                    scandal_penalty -= 4
                    jd_severity = "warning"

        # Suspicious Chinese / Taiwan client disguised game/payment
        if any(w in full_text for w in ["tiếng hoa", "tiếng trung", "chinese speaking", "khách hàng châu á"]) and any(w in full_text for w in ["game", "payment", "thanh toán", "nạp rút"]):
            risk_tags.append("⚠️ Cần lưu ý: Dự án game/thanh toán phục vụ thị trường nói tiếng Trung (mô hình thường thấy ở game cược)")
            scandal_penalty -= 4
            if jd_severity == "none":
                jd_severity = "warning"

        # Anonymous / Headhunter Scan
        is_anonymous = bool(ANONYMOUS_RE.search(comp_lower))
        if is_anonymous and not is_gambling:
            risk_tags.append("ℹ️ Tuyển qua Agency / Headhunter: Chưa công khai rõ công ty mẹ và văn phòng thực tế")
            scandal_penalty -= 2

        # Toxic contract / workplace red flags inside JD
        for rx, pts, sev, msg in JD_RED_FLAG_PATTERNS:
            if rx.search(full_text):
                risk_tags.append(msg)
                scandal_penalty += pts  # pts is negative
                if sev == "danger":
                    jd_severity = "danger"
                elif sev == "warning" and jd_severity == "none":
                    jd_severity = "warning"

        return is_gambling, is_anonymous, risk_tags, scandal_penalty, jd_severity

    def analyze(self, company: str, title: str = "", description: str = "", location: str = "") -> dict[str, Any]:
        comp_clean = (company or "").strip()
        comp_lower = comp_clean.lower()
        full_text = f"{company} {title} {location} {description}".lower()
        clean_name = self.clean_company_name(comp_clean)

        # Always run JD & scam/red-flag scan first
        is_gambling, is_anonymous, risk_tags, jd_penalty, jd_severity = self._scan_red_flags(comp_clean, full_text)

        # Check known verified companies
        for k_name, k_info in KNOWN_COMPANIES.items():
            if k_name in comp_lower:
                intel = dict(k_info)
                intel["clean_name"] = clean_name
                intel["diligence_links"] = self._build_links(clean_name, comp_clean)
                if "is_foreign" not in intel:
                    intel["is_foreign"] = not ("việt nam" in intel["origin"].lower() and "/" not in intel["origin"])

                known_rep = intel.get("reputation_level", "clean")
                known_pen = int(intel.get("scandal_penalty", 0) or 0)
                total_pen = known_pen + jd_penalty
                rev_summary = intel.get("review_summary", "")

                merged_tags = list(risk_tags)
                if rev_summary:
                    prefix = "⚠️ Review cộng đồng:" if known_rep in ("warning", "caution") else "✅ Review cộng đồng:"
                    merged_tags.insert(0, f"{prefix} {rev_summary}")

                # Escalate trust/reputation if JD red flags detected
                trust_level = intel.get("trust_level", "safe")
                trust_label = intel.get("trust_label", "✅ Doanh nghiệp chính ngạch")
                rep_level = known_rep

                if jd_severity == "danger":
                    trust_level = "danger"
                    rep_level = "danger"
                    trust_label = "🚨 CẢNH BÁO CAO: Phát hiện Red Flag nghiêm trọng trong JD"
                    reputation_badge = "🚨 Red Flag / Phốt nặng"
                elif trust_level == "warning" or jd_severity == "warning":
                    trust_level = "warning"
                    if rep_level == "clean":
                        rep_level = "warning"
                    if jd_severity == "warning" and known_rep != "warning":
                        trust_label = f"⚠️ Lưu ý điều khoản JD ({trust_label})"
                    reputation_badge = "⚠️ Cảnh báo Phốt / Review"
                elif rep_level == "caution":
                    reputation_badge = "🟡 Lưu ý Review Cty"
                else:
                    reputation_badge = "✅ Review Sạch / Tốt"

                intel["risk_tags"] = merged_tags
                intel["scandal_penalty"] = total_pen
                intel["reputation_level"] = rep_level
                intel["reputation_badge"] = reputation_badge
                intel["trust_level"] = trust_level
                intel["trust_label"] = trust_label
                return intel

        # 3. Detect Entity Type
        entity_type = "🏢 Doanh nghiệp CNTT"
        if is_anonymous:
            entity_type = "🕵️ Tuyển qua Headhunter / Agency (Khách hàng ẩn danh)"
        elif "freelancer" in comp_lower or "upwork" in comp_lower:
            entity_type = "💼 Khách hàng cá nhân / Dự án tự do (Freelance)"
        elif any(w in full_text for w in ["outsourcing", "it service", "software service", "gia công", "khách hàng"]):
            entity_type = "⚙️ IT Outsourcing / Dịch vụ phần mềm"
        elif any(w in full_text for w in ["sản phẩm", "our product", "our platform", "saas", "startup"]):
            entity_type = "🏢 Product (Phát triển sản phẩm riêng)"

        # 4. Detect Origin / Headquarters
        origin = "🌐 Chưa rõ / Đang cập nhật"
        if any(w in comp_lower for w in ["việt nam", "vietnam", "tnhh", "cổ phần", "bản viên", "suntek", "pecc2"]):
            origin = "🇻🇳 Việt Nam"
        elif any(w in full_text for w in ["mỹ", "usa", "united states", "california", "new york", "san francisco"]):
            origin = "🇺🇸 Mỹ (USA)"
        elif any(w in full_text for w in ["nhật", "japan", "tokyo"]):
            origin = "🇯🇵 Nhật Bản"
        elif any(w in full_text for w in ["singapore", "sing"]):
            origin = "🇸🇬 Singapore"
        elif any(w in full_text for w in ["hàn quốc", "korea", "seoul"]):
            origin = "🇰🇷 Hàn Quốc"
        elif any(w in full_text for w in ["châu âu", "europe", "uk", "france", "germany", "poland", "pháp", "đức"]):
            origin = "🇪🇺 Châu Âu"
        elif any(w in full_text for w in ["úc", "australia", "sydney", "melbourne"]):
            origin = "🇦🇺 Úc (Australia)"
        elif any(w in full_text for w in ["indonesia", "jakarta"]):
            origin = "🇮🇩 Indonesia"
        elif any(w in full_text for w in ["philippines", "manila", "makati"]):
            origin = "🇵🇭 Philippines"
        elif any(w in full_text for w in ["campuchia", "cambodia"]):
            origin = "🇰🇭 Campuchia"
        elif "hồ chí minh" in location.lower() or "ho chi minh" in location.lower() or "hcm" in location.lower():
            origin = "🇻🇳 Văn phòng tại TP.HCM"

        # 5. Detect Industry
        industry = "Phần mềm & Công nghệ thông tin"
        if is_gambling:
            industry = "🚨 Nghi vấn iGaming / Game bài cờ bạc"
        elif any(w in full_text for w in ["insurtech", "bảo hiểm"]):
            industry = "Bảo hiểm công nghệ (Insurtech)"
        elif any(w in full_text for w in ["fintech", "banking", "ngân hàng", "tài chính", "thanh toán", "payment"]):
            industry = "Tài chính & Ngân hàng (FinTech)"
        elif any(w in full_text for w in ["cybersecurity", "bảo mật", "an ninh mạng", "security"]):
            industry = "An ninh mạng & Bảo mật (Cybersecurity)"
        elif any(w in full_text for w in ["telecom", "viễn thông", "network", "mạng", "5g"]):
            industry = "Viễn thông & Mạng (Telecom / Networking)"
        elif any(w in full_text for w in ["game", "gaming"]) and not is_gambling:
            industry = "Phát triển Game chính ngạch (Game Studio)"
        elif any(w in full_text for w in ["e-commerce", "thương mại điện tử", "retail", "bán lẻ"]):
            industry = "Thương mại điện tử (E-commerce)"
        elif any(w in full_text for w in ["healthcare", "y tế", "sức khỏe", "hospital"]):
            industry = "Y tế & Sức khỏe (HealthTech)"
        elif any(w in full_text for w in ["crypto", "blockchain", "web3", "digital asset"]):
            industry = "Tài sản số & Tiền mã hoá (Crypto / Web3)"

        # 6. Trust & Reputation Assessment
        if is_gambling:
            trust_level = "danger"
            reputation_level = "danger"
            reputation_badge = "🚨 Cờ bạc / iGaming!"
            trust_label = "🚨 CẢNH BÁO CAO: Dấu hiệu Cờ bạc / iGaming trá hình"
        elif jd_severity == "danger":
            trust_level = "danger"
            reputation_level = "danger"
            reputation_badge = "🚨 Red Flag / Phốt nặng"
            trust_label = "🚨 CẢNH BÁO CAO: Phát hiện Red Flag nghiêm trọng trong JD"
        elif jd_severity == "warning":
            trust_level = "warning"
            reputation_level = "warning"
            reputation_badge = "⚠️ Cảnh báo Điều khoản / OT"
            trust_label = "⚠️ CẦN LƯU Ý: Phát hiện điều khoản nhạy cảm (OT / Thứ 7 / Phạt)"
        elif is_anonymous:
            trust_level = "warning"
            reputation_level = "warning"
            reputation_badge = "⚠️ Khách hàng ẩn danh"
            trust_label = "⚠️ CẦN LƯU Ý: Khách hàng ẩn danh (Hỏi kỹ danh tính công ty mẹ khi phỏng vấn)"
        else:
            trust_level = "neutral"
            reputation_level = "neutral"
            reputation_badge = ""
            trust_label = "ℹ️ Chưa ghi nhận phốt lớn (Hãy bấm link tra cứu bên dưới trước khi nộp)"

        review_summary = (
            "Chưa ghi nhận phốt lớn trên dữ liệu nội bộ; nên kiểm tra thêm ReviewCôngTy/ITviec qua nút tra cứu."
            if reputation_level == "neutral"
            else (risk_tags[0] if risk_tags else trust_label)
        )

        is_foreign = (
            not origin.startswith("🇻🇳")
            and not origin.startswith("🌐")
            and not is_anonymous
            and "freelancer" not in comp_lower
            and "jobsgo" not in comp_lower
        )

        return {
            "origin": origin,
            "is_foreign": is_foreign,
            "entity_type": entity_type,
            "industry": industry,
            "owner_info": "Tra cứu pháp nhân, người đại diện và đánh giá nhân sự qua các liên kết bên dưới",
            "trust_level": trust_level,
            "trust_label": trust_label,
            "reputation_level": reputation_level,
            "reputation_badge": reputation_badge,
            "scandal_penalty": jd_penalty,
            "review_summary": review_summary,
            "risk_tags": risk_tags,
            "clean_name": clean_name,
            "diligence_links": self._build_links(clean_name, comp_clean)
        }

    def _build_links(self, clean_name: str, raw_name: str) -> dict[str, str]:
        encoded_clean = urllib.parse.quote(clean_name)
        encoded_raw = urllib.parse.quote(raw_name)
        return {
            "glassdoor": f"https://www.glassdoor.com/Search/results.htm?keyword={encoded_clean}",
            "vietnamworks": f"https://www.vietnamworks.com/tim-viec-lam?q={encoded_clean}",
            "indeed": f"https://vn.indeed.com/companies?q={encoded_clean}",
            "linkedin": f"https://www.linkedin.com/search/results/companies/?keywords={encoded_clean}",
            "masothue": f"https://masothue.com/?q={encoded_clean}",
            "google_reviews": f"https://www.google.com/search?q={encoded_clean}+review+c%C3%B4ng+ty+OR+ph%E1%BB%91t",
            "google_fraud_check": f"https://www.google.com/search?q={encoded_raw}+%22ph%E1%BB%91t%22+OR+%22l%E1%BB%ABa+%C4%91%E1%BA%A3o%22+OR+%22c%E1%BB%9D+b%E1%BA%A1c%22",
            # Legacy keys for backwards compatibility
            "reviewcongty": f"https://www.google.com/search?q={encoded_clean}+review+c%C3%B4ng+ty",
            "itviec": f"https://www.google.com/search?q=site:itviec.com+{encoded_clean}",
        }
