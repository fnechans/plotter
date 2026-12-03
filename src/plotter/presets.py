from .canvas import canvas
from .pad import pad
from .histo import histo
from . import loader
from .legend import legend

import ROOT
from typing import List, Optional
import copy

import logging

log = logging.getLogger(__name__)


def _xrange_from_nonempty_bins(histos: List[histo]):
    """Return the span from the first to the last non-empty visible bin."""
    if len(histos) == 0:
        raise ValueError("At least one histogram is required to derive x-range.")

    reference = histos[0].th
    xMin = reference.GetBinLowEdge(1)
    xMax = reference.GetBinLowEdge(reference.GetNbinsX() + 1)

    found_content = False
    for wrapped_histo in histos:
        hist = wrapped_histo.th
        first_nonzero = None
        last_nonzero = None

        for i_bin in range(1, hist.GetNbinsX() + 1):
            if hist.GetBinContent(i_bin) == 0:
                continue
            if first_nonzero is None:
                first_nonzero = i_bin
            last_nonzero = i_bin

        if first_nonzero is None or last_nonzero is None:
            continue

        hist_xmin = hist.GetBinLowEdge(first_nonzero)
        hist_xmax = hist.GetBinLowEdge(last_nonzero + 1)

        if not found_content:
            xMin = hist_xmin
            xMax = hist_xmax
            found_content = True
            continue

        xMin = min(xMin, hist_xmin)
        xMax = max(xMax, hist_xmax)

    return (xMin, xMax)


class simple:
    def __init__(
        self,
        plotName: str = "",
        xTitle: Optional[str] = None,
        yTitle: Optional[str] = "Events",
        isTH1: bool = True,
        autoY=True,
    ):
        self.canvas = canvas(plotName)

        self.mainPad = pad(
            "main",
            configPath=loader.path() + "configs/pad.json",
            isTH1=isTH1,
            autoY=autoY,
        )
        self.canvas.add_pad(self.mainPad)
        self.mainPad.set_title(xTitle, yTitle)

    def add_and_plot(self, hs: List[histo]):
        if len(hs) == 0:
            log.error("List of MC histograms is empty")
            raise RuntimeError

        self.hs = hs

        self.mainPad.add_histos(self.hs)
        self.mainPad.plot_histos()

        self.canvas.tcan.cd()
        self.leg = legend()
        self.leg.add_histos(self.hs)
        self.leg.create_and_draw()

    def logx(self, doLog=True):
        self.mainPad.logx(doLog)

    def set_xrange(self, min, max):
        self.mainPad.set_xrange(min, max)

    def set_yrange(self, min, max):
        self.mainPad.set_yrange(min, max)

    def save(self, plotName: str, verbose=False):
        self.canvas.save(plotName, verbose)


class dataMC:
    def __init__(
        self,
        plotName: str = "",
        xTitle: Optional[str] = None,
        yTitle: Optional[str] = "Events",
        ratioTitle: str = "Data / MC",
        fraction: float = 0.3,
        ratio_limits=(0.701, 1.299),
        nonEmpty=True,
    ):
        self.custom_xrange = False
        self.nonEmpty = nonEmpty

        self.canvas = canvas(plotName)

        self.mainPad = pad(
            "main", yl=fraction, configPath=loader.path() + "configs/pad_dm.json"
        )
        self.canvas.add_pad(self.mainPad)
        self.mainPad.set_title(xTitle, yTitle)
        self.mainPad.margins(down=0)

        self.ratioPad = pad(
            "ratio", yh=fraction, configPath=loader.path() + "configs/pad_dm.json"
        )
        self.canvas.add_pad(self.ratioPad)
        if ratio_limits is not None:
            low, high = ratio_limits
            self.ratioPad.set_yrange(low, high)

        self.ratioPad.margins(up=0)
        self.ratioPad.set_title(xTitle, ratioTitle)

    def add_and_plot(
        self, hData: histo, _hMCs: List[histo], _hShapes: List[histo] = [], shapes_vs_mc=False
    ):

        if len(_hMCs) == 0:
            log.error("List of MC histograms is empty")
            raise RuntimeError

        self.hData = hData

        # stack the MC
        self.hMCs: List[histo] = []
        for _hMC in _hMCs:
            hMC = _hMC.clone("stack")
            if len(self.hMCs) != 0:
                hMC.linewidth = 0  # do not show stat of individual stack components
            for hOther in self.hMCs:
                hOther.th.Add(hMC.th)
            self.hMCs.append(hMC)

        # MC stat uncertainty
        if len(self.hMCs):
            hMC_stat = self.hMCs[0].clone("Stack MC stat")
            hMC_stat.color = ROOT.kGray + 1
            hMC_stat.linecolor = "blue"
            hMC_stat.linewidth = 3
            hMC_stat.inlegend = False

            # todo custom config
            cfgErr = loader.load_config(loader.path() + "configs/err.json")
            hMC_stat.style_histo(cfgErr)
            hMC_stat.drawoption = "e2"

            hMC_stat_line = hMC_stat.clone("Stack MC stat line")
            hMC_stat_line.drawoption = "hist"
            hMC_stat_line.fillstyle = "hollow"
            hMC_stat_line.linecolor = "darkblue"
            hMC_stat_line.linewidth = 2
            hMC_stat_line.inlegend = False

            self.hMCs.append(hMC_stat)
            self.hMCs.append(hMC_stat_line)

        self.mainPad.add_histos(self.hMCs)

        self.hShapes = _hShapes
        if self.hShapes != []:
            self.mainPad.add_histos(self.hShapes)
        self.mainPad.add_histo(hData)
        self.mainPad.plot_histos()

        if self.hShapes != []:
            if not shapes_vs_mc:
                self.hErr = self.hData.get_ratio(self.hData)
                self.hErr.title = "Data Stat. Unc."
                self.hRatio = self.hMCs[0].get_ratio(self.hData, fillToLine=False)
            #    self.hRatioShapes = [h.get_ratio(self.hData) for h in self.hShapes]
                self.ratioPad.add_histos([self.hErr, self.hRatio])
            #    self.ratioPad.add_histos(self.hRatioShapes)
            if shapes_vs_mc:
                self.hErr = self.hMCs[0].get_ratio(self.hMCs[0])
                self.hErr.title = "MC Stat. Unc."
                self.hRatio = hData.get_ratio(self.hMCs[0], fillToLine=False)
                self.hRatioShapes = [self.hMCs[0].get_ratio(h) for h in self.hShapes]
                # hacking, copy all properties properly
                for hRatio, h in zip(self.hRatioShapes, self.hShapes):
                    hRatio.linewidth = 2
                    hRatio.linecolor = h.linecolor
                    hRatio.fillcolor = h.fillcolor
                    hRatio.markerstyle = h.markerstyle
                    hRatio.markersize = h.markersize
                self.ratioPad.add_histos([self.hErr])
                self.ratioPad.add_histos(self.hRatioShapes)
                self.ratioPad.add_histos([self.hRatio])
        else:
            self.hErr = self.hMCs[0].get_ratio(self.hMCs[0])
            self.hErr.title = "MC Stat. Unc."
            self.hRatio = hData.get_ratio(self.hMCs[0], fillToLine=False)
            self.ratioPad.add_histos([self.hErr, self.hRatio])

        self.hErr.color = ROOT.kGray + 1
        # TODO: custom config
        cfgErr = loader.load_config(loader.path() + "configs/err.json")
        self.hErr.style_histo(cfgErr)

        self.ratioPad.plot_histos()

        self.update_ranges()

    def update_ranges(self):

        if self.nonEmpty and not self.custom_xrange:
            (xmin, xmax) = self._xrange_emptysupressed()
            self.mainPad.set_xrange(xmin, xmax)
            self.ratioPad.set_xrange(xmin, xmax)

        self.mainPad.update_range()
        self.ratioPad.update_range()

    def _xrange_emptysupressed(self):
        """Determine x range from the first to the last non-empty bin."""
        xrange_histos = [self.hData]
        if len(self.hMCs) != 0:
            xrange_histos.append(self.hMCs[0])
        xrange_histos.extend(self.hShapes)
        return _xrange_from_nonempty_bins(xrange_histos)

    def set_xrange(self, min, max):
        self.custom_xrange = True
        self.mainPad.set_xrange(min, max)
        self.ratioPad.set_xrange(min, max)

    def logx(self, doLog=True):
        self.mainPad.logx(doLog)
        self.ratioPad.logx(doLog)

    def draw_legend(self, nColumns: int = 1):
        self.canvas.tcan.cd()
        self.leg = legend(nColumns=nColumns)
        self.leg.add_histo(self.hData)
        self.leg.add_histos(self.hMCs)
        self.leg.add_histo(self.hErr)
        if self.hShapes != []:
            self.leg.add_histos(self.hShapes)
        self.leg.create_and_draw()

    def save(self, plotName: str, verbose=False):
        if verbose:
            print(plotName)
        self.canvas.save(plotName)


class fraction:
    """E.g. to display fraction of background/signal"""

    def __init__(
        self,
        plotName: str = "",
        xTitle: Optional[str] = None,
        yTitle: Optional[str] = "Fraction",
    ):
        self.canvas = canvas(plotName)

        self.mainPad = pad("fraction")
        self.canvas.add_pad(self.mainPad)
        self.mainPad.set_title(xTitle, yTitle)

    def add_and_plot(self, hToAll: List[histo], hToFrac: List[histo]):
        """Combine all from hToAll, display fraction of all in hToFrac."""

        if len(hToAll) == 0 or len(hToFrac) == 0:
            log.error("List of MC histograms is empty")
            raise RuntimeError

        # stack the MC
        self.hFrac: List[histo] = []
        self.hAll: histo
        first = True
        for h in hToAll:
            if first:
                self.hAll = copy.copy(h)
                self.hAll.th = h.th.Clone("stack")
                first = False
            else:
                self.hAll.th.Add(h.th)

        for h in hToFrac:
            hF = h.clone("stack")
            hF.th.Divide(self.hAll.th)
            self.hFrac.append(hF)

        self.mainPad.add_histos(self.hFrac)
        self.mainPad.plot_histos()

        self.canvas.tcan.cd()
        self.leg = legend()
        self.leg.add_histos(self.hFrac)
        self.leg.create_and_draw()

    def set_xrange(self, min, max):
        self.mainPad.set_xrange(min, max)

    def logx(self, doLog=True):
        self.mainPad.logx(doLog)

    def save(self, plotName: str, verbose=False):
        self.canvas.save(plotName, verbose)


class Comparison:
    def __init__(
        self,
        plotName: str = "",
        xTitle: Optional[str] = "",
        yTitle: Optional[str] = "Events",
        ratioTitle: str = "Ratio",
        fraction: float = 0.3,
        show_nonEmptyOnly: bool = True,
    ):
        self.canvas = canvas(plotName)

        self.mainPad = pad(
            "main", yl=fraction, configPath=loader.path() + "configs/pad_dm.json"
        )
        self.canvas.add_pad(self.mainPad)
        self.mainPad.set_title(xTitle, yTitle)
        self.mainPad.margins(down=0)

        self.ratioPad = pad(
            "ratio", yh=fraction, configPath=loader.path() + "configs/pad_dm.json"
        )
        self.canvas.add_pad(self.ratioPad)
        self.ratioPad.set_yrange(0.701, 1.299)
        self.ratioPad.margins(up=0)
        self.ratioPad.set_title(xTitle, ratioTitle)

        self.nonEmpty = show_nonEmptyOnly
        self.custom_xrange = None

    def add_and_plot(self, histos: List[histo]):
        if len(histos) == 0:
            log.error("List of MC histograms is empty")
            raise RuntimeError

        # stack the MC
        self.histos = histos

        self.mainPad.add_histos(self.histos)
        self.mainPad.plot_histos()

        self.hErr = self.histos[0].get_ratio(self.histos[0])
        self.hErr.color = ROOT.kGray + 1
        # TODO: custom config
        cfgErr = loader.load_config(loader.path() + "configs/err.json")
        self.hErr.style_histo(cfgErr)

        self.hRatios = []
        first = True
        for h in self.histos:
            if first:
                first = False
                continue
            hR = h.get_ratio(self.histos[0], fillToLine=False)
            self.hRatios.append(hR)
        self.ratioPad.add_histos([self.hErr] + self.hRatios)
        self.ratioPad.plot_histos()

        self.canvas.tcan.cd()
        self.leg = legend()
        self.leg.add_histos(self.histos)
        self.leg.create_and_draw()

        self.update_ranges()

    def draw_legend(self, nColumns: int = 1):
        self.canvas.tcan.cd()
        self.leg = legend(nColumns=nColumns)
        for h in self.histos:
            self.leg.add_histo(h)
        self.leg.add_histo(self.hErr)
        self.leg.create_and_draw()

    def update_ranges(self):

        if self.nonEmpty and not self.custom_xrange:
            (xmin, xmax) = self._xrange_emptysupressed()
            self.mainPad.set_xrange(xmin, xmax)
            self.ratioPad.set_xrange(xmin, xmax)

        self.mainPad.update_range()
        self.ratioPad.update_range()

    def _xrange_emptysupressed(self):
        """Determine x range from the first to the last non-empty bin."""
        return _xrange_from_nonempty_bins(self.histos)

    def set_xrange(self, min, max):
        self.custom_xrange = True
        self.mainPad.set_xrange(min, max)
        self.ratioPad.set_xrange(min, max)

    def set_yrange(self, min, max):
        self.mainPad.set_yrange(min, max)

    def logx(self, doLog=True):
        self.mainPad.logx(doLog)
        self.ratioPad.logx(doLog)

    def save(self, plotName: str, verbose=False):
        self.canvas.save(plotName, verbose)
