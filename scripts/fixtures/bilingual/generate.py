"""Generate a synthetic, non-archive bilingual QA fixture."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from report_kit import Doc, bi, i18n_text, add_flow_chart

def fixture():
    d=Doc("Synthetic EN/RU", bilingual=True)
    d.hero(bi("Synthetic", "Пример"), bi("Test report","Тестовый отчёт"),
           bi(("A synthetic introduction. "*20).strip(),"Синтетический пример."))
    d.bi_section("flow",("1 · Flow","1 · Ход"),("Score flow","Ход счёта"))
    d.p(bi("We won 1 of 2 points.","Выиграли 1 из 2 очков."))
    d.table([bi("Rotation","Расстановка")],[[i18n_text("Won","Выиграно")]],
            caption=bi("Synthetic sample","Учебный пример"))
    timeline=[dict(rally=1,before=[0,0],after=[1,0],serving="us",
                   serving_source="observed",review_status="reviewed",
                   phase="serve",phase_confidence="high"),
              dict(rally=2,before=[1,0],after=[1,1],serving="us",
                   serving_source="inferred",review_status="reviewed",
                   phase="transition",phase_confidence="medium")]
    st=dict(score_timeline=timeline,logged_rallies=2,missing_rallies=4,gaps=[[3,6]],official_score=[4,2])
    add_flow_chart(d,"qa-chart",st,"Visitors",home_label="Home",title="Set 1",
                   caption="Two observations; four missing rallies.",highlights=[{"from":1,"to":1,"label":"Point"}],
                   ru=dict(away_label="Гости",home_label="Хозяева",title="Партия 1",
                           caption="Два наблюдения; четыре пропущенных розыгрыша.",highlight_labels=["Очко"]))
    d.bi_section("later",("2 · Plan","2 · План"),("Next steps","Следующие шаги"))
    d.add_bilingual("<p>Repeat practice.</p>","<p>Повторить упражнение.</p>","Repeat practice.","Повторить упражнение.")
    return d

if __name__=="__main__":
    d=fixture()
    root=Path(__file__).parent
    (root/"report.html").write_text(d.render(),encoding="utf-8")
    (root/"report.md").write_text(d.markdown(),encoding="utf-8")
