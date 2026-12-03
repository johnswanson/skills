"""The gate's reading of a commit subject: the labels before "Category N:", and the message it commits.

Run from this folder: python3 -m unittest test_subject
"""
import importlib.machinery, importlib.util, os, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("refactor", os.path.join(HERE, "..", "refactor"))
spec = importlib.util.spec_from_loader("refactor", loader)
refactor = importlib.util.module_from_spec(spec)
loader.exec_module(refactor)


class Subject(unittest.TestCase):
    def test_no_label_one_label_and_a_label_before_batch_are_accepted(self):
        for subject in ["Category 1: extract f (by hand)",
                        "refactor: Category 1: extract f (by hand)",
                        "batch: Category 1: state the contracts of f and g (by hand)",
                        "docs: batch: Category 1: state the contracts of f and g (by hand)",
                        "chore(billing)!: batch: Category 1: rename locals (by hand)"]:
            self.assertTrue(refactor.SUBJECT.match(subject), subject)

    def test_three_labels_and_a_missing_category_are_refused(self):
        for subject in ["a: b: c: Category 1: extract f (by hand)",
                        "docs: batch: state the contracts of f and g (by hand)",
                        "docs: Category 4: extract f (by hand)"]:
            self.assertFalse(refactor.SUBJECT.match(subject), subject)

    def test_the_committed_subject_keeps_every_label(self):
        self.assertEqual(refactor.commit_message("docs: batch: Category 1: state the contracts of f and g (by hand)"),
                         "docs: batch: state the contracts of f and g\n\n"
                         "Move: safe anywhere (category 1)\nMade-with: by hand")


if __name__ == "__main__":
    unittest.main()
