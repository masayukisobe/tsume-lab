# Tsume analysis and evidence checker

公開済み詰将棋の[作品別分析・技法・検証演習の索引](notes/README.md)（[初回7作品の概要](notes/published-works.md)）と、保存済み証拠の構造を調べるPython CLI。自作・未公開の作図、棋譜原本、個人用アーカイブ、エンジンは含まない。

```sh
python3 -B check.py --help
python3 -B tests/test_release.py
python3 -B check.py --enumeration enumeration.json --certificate certificate.json
```

最後のコマンドには利用者が用意した別々のJSONが必要。列挙 `tsume-enumeration-v1` は根・入口・規則・履歴・出典と、各着手列に結びついた完全列挙を記録する。証明 `tsume-no-mate3-v1` は同じ文脈、上限3、攻方初手ごとの反証応手と、その後の各合法王手への逃れを記録する。テストには構造専用の合成入力例がある。列挙を別途信頼できる形で保存し、必要に応じ `--enumeration-sha256` で固定する。

`NO_LE3_ARCHIVE` は保存列挙に対する被覆の確認。合法性・列挙の完全性を独立に判定せず、持ち込んだ履歴や出典の真正性も保証しない。欠落・文脈不一致は `UNKNOWN`。局面の生成・詰み探索はしない。標準ライブラリのみ。外部エンジンはこのCLIの依存ではなく、同梱・リンクもしていない。別途使用する場合にはその配布元とライセンスに従う。

構想探索には [探索ハーネス](skills/explore-tsume-composition/SKILL.md) と [普通詰将棋の規則表](skills/explore-tsume-composition/references/ordinary-tsume-rules.md) を参照。どちらも設計と検証の役割を分け、盤面ソルバーを代替しない。

MITはこのリポジトリのオリジナルな文章とコードに適用。リンク先の作品、棋譜・画像・外部プログラムには適用しない。

### 任意の外部エンジン

`engine/YaneuraOu` は公開上流のGPL-3.0サブモジュール。固定コミットは
`369937c063ed8e20ab012903ba6c920d8c21e25e`。上流の手順で詰将棋対応バイナリを作り、別プロセスとして実行する。バイナリの同梱・リンクはしない。本体のMITは上流に適用されない。

```sh
git submodule update --init engine/YaneuraOu
git -C engine/YaneuraOu rev-parse HEAD
python3 -B usi_mate.py --engine /path/to/engine --sfen '入力SFEN' --ms 1000
```

先行着手は `--move` で順に渡す。エンジンの返答はログと同じ位置づけで、独立証明や最短性ではない。時間切れや未実装は `UNKNOWN`。保存済み証明のCLIとは分離している。模擬USIプロセスで返答・手順伝達・タイムアウトを検査。実エンジンでは平手初期局面に対する `nomate` 応答を確認した。長編の完全性を保証するものではない。
