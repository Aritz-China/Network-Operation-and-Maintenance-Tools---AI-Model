import difflib

class ConfigDiffer:
    @staticmethod
    def compare_configs(old_config, new_config):
        """
        Compare two configuration strings and return a HTML formatted diff.
        """
        old_lines = old_config.splitlines()
        new_lines = new_config.splitlines()
        
        diff = difflib.HtmlDiff(wrapcolumn=80).make_file(old_lines, new_lines, context=True, numlines=2)
        return diff

    @staticmethod
    def compare_text(old_text, new_text):
        """
        Return a simple list of differences.
        """
        diff = difflib.unified_diff(
            old_text.splitlines(),
            new_text.splitlines(),
            fromfile='Original',
            tofile='Modified',
            lineterm=''
        )
        return list(diff)
